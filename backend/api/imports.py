"""导入已有翻译文件 API。"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from backend.i18n import t

from .. import db, importer

router = APIRouter(prefix="/api/projects", tags=["imports"])


class PathReq(BaseModel):
    path: str


class ApplyReq(PathReq):
    target: str = "db"  # db | csv | both
    overwrite: bool = False
    dry_run: bool = False
    lang_column: str = "zh_TW"


def _project(pid):
    project = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not project:
        raise HTTPException(404, t("项目不存在"))
    return project


def _entries(pid):
    return db.query(
        "SELECT id,source,translation,status FROM entries WHERE project_id=? ORDER BY id", (pid,)
    )


def _parse_and_preview(pid, filename, data):
    kind, pairs, stats = importer.parse_file(filename, data)
    preview = importer.preview_pairs(_entries(pid), pairs)
    return kind, pairs, stats, preview


def _apply(project, filename, data, req: ApplyReq):
    pid = project["id"]
    target = (req.target or "db").lower()
    if target not in ("db", "csv", "both"):
        raise HTTPException(400, t("不支持的目标: {target}", target=req.target))
    try:
        kind, pairs, stats, preview = _parse_and_preview(pid, filename, data)
        result = {
            "ok": True,
            "file": filename,
            "kind": kind,
            "summary": stats,
            "preview": preview,
            "target": target,
        }
        if target in ("db", "both"):
            result["db"] = importer.apply_to_db(
                pid, pairs, overwrite=req.overwrite, dry_run=req.dry_run
            )
        if target in ("csv", "both"):
            result["csv"] = importer.apply_to_csv(
                project, pairs, lang_column=req.lang_column, dry_run=req.dry_run
            )
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/import/candidates")
def import_candidates(pid: int):
    project = _project(pid)
    return {"candidates": importer.candidate_files(project)}


@router.post("/{pid}/import/preview")
def import_preview(pid: int, req: PathReq):
    project = _project(pid)
    try:
        path = importer.resolve_candidate(project, req.path)
        kind, _pairs, stats, preview = _parse_and_preview(pid, path.name, path.read_bytes())
        return {
            "file": str(path.relative_to(Path(project["game_dir"]).resolve())),
            "kind": kind,
            "summary": stats,
            "preview": preview,
        }
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/import/preview-upload")
async def import_preview_upload(pid: int, file: Annotated[UploadFile, File()]):
    _project(pid)
    try:
        data = await file.read()
        kind, _pairs, stats, preview = _parse_and_preview(pid, file.filename or "upload", data)
        return {
            "file": file.filename or "",
            "kind": kind,
            "summary": stats,
            "preview": preview,
        }
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/import/apply")
def import_apply(pid: int, req: ApplyReq):
    project = _project(pid)
    try:
        path = importer.resolve_candidate(project, req.path)
        rel = str(path.relative_to(Path(project["game_dir"]).resolve()))
        return _apply(project, rel, path.read_bytes(), req)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/import/apply-upload")
async def import_apply_upload(
    pid: int,
    file: Annotated[UploadFile, File()],
    target: Annotated[str, Form()] = "db",
    overwrite: Annotated[bool, Form()] = False,
    dry_run: Annotated[bool, Form()] = False,
    lang_column: Annotated[str, Form()] = "zh_TW",
):
    project = _project(pid)
    data = await file.read()
    req = ApplyReq(
        path=file.filename or "",
        target=target,
        overwrite=overwrite,
        dry_run=dry_run,
        lang_column=lang_column,
    )
    return _apply(project, file.filename or "upload", data, req)
