"""RPG Maker 说话人名字扫描与补全 API。"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.i18n import t

from .. import db
from ..engines.rpgmaker import hendrix, names

router = APIRouter(prefix="/api/projects", tags=["names"])


class NamesApplyReq(BaseModel):
    names: dict[str, str]
    lang_column: str = "zh_TW"
    dry_run: bool = False


def _layout(pid):
    project = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not project:
        raise HTTPException(404, t("项目不存在"))
    if not str(project.get("engine", "")).startswith("rpgmaker-"):
        raise HTTPException(400, t("说话人名字扫描仅支持 RPG Maker MV/MZ 项目"))
    try:
        return hendrix.detect_layout(project["game_dir"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/names")
def get_names(pid: int):
    layout = _layout(pid)
    settings = db.get_settings()
    glossary = {g["term"]: g["translation"] for g in db.glossary_for(pid)}
    rows = names.scan_names(layout, settings, glossary)
    return {
        "total": len(rows),
        "missing": sum(1 for r in rows if not r["translation"]),
        "names": rows,
    }


@router.post("/{pid}/names/apply")
def apply_names(pid: int, req: NamesApplyReq):
    layout = _layout(pid)
    if req.lang_column not in hendrix.TRANSLATION_COLUMNS:
        raise HTTPException(400, t("不支持的译文列: {lang_column}", lang_column=req.lang_column))
    try:
        return names.apply_names(
            layout, req.names, lang_column=req.lang_column, dry_run=req.dry_run
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
