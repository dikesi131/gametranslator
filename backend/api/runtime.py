"""RPG Maker MV/MZ 运行时汉化（Hendrix）管理。

CSV 由 translator 生成/合并；插件安装、检查、卸载复用外部安装器。
"""

import csv
import io

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from backend.i18n import t

from .. import db
from ..engines.rpgmaker import coverage, hendrix

router = APIRouter(prefix="/api/projects", tags=["runtime"])


class CsvReq(BaseModel):
    lang_column: str = "zh_TW"
    dry_run: bool = False


class InstallReq(CsvReq):
    default_language: str = "zh_TW"
    partial_matching: bool = True
    use_cache: bool = True
    install_name_window: bool = True
    force: bool = False
    reset_config: bool = False


class UninstallReq(BaseModel):
    dry_run: bool = False
    restore_config: bool = False


def _project(pid):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, t("项目不存在"))
    if not str(p.get("engine", "")).startswith("rpgmaker-"):
        raise HTTPException(400, t("运行时汉化仅支持 RPG Maker MV/MZ 项目"))
    return p


def _layout(project):
    try:
        return hendrix.detect_layout(project["game_dir"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _project_rows(pid):
    return db.query(
        "SELECT source, translation FROM entries WHERE project_id=? ORDER BY id", (pid,)
    )


def _translated_count(pid):
    return db.query_one(
        "SELECT COUNT(*) AS c FROM entries WHERE project_id=? AND translation != ''", (pid,)
    )["c"]


@router.get("/{pid}/runtime/status")
def runtime_status(pid: int):
    project = _project(pid)
    layout = _layout(project)
    settings = db.get_settings()
    try:
        result = hendrix.status(layout)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    installer = hendrix.find_installer(settings)
    plugin = hendrix.find_plugin(settings)
    name_window = hendrix.find_name_window(settings)
    result.update(
        {
            "database_translations": _translated_count(pid),
            "installer_path": str(installer) if installer else "",
            "installer_available": installer is not None,
            "hendrix_plugin_path": str(plugin) if plugin else "",
            "hendrix_plugin_available": plugin is not None,
            "name_window_path": str(name_window) if name_window else "",
            "name_window_available": name_window is not None,
        }
    )
    return result


@router.get("/{pid}/runtime/coverage")
def runtime_coverage(pid: int, limit: int = 100, format: str = "json"):
    project = _project(pid)
    layout = _layout(project)
    entries = db.query(
        "SELECT id,kind,file,json_path,source,translation FROM entries "
        "WHERE project_id=? ORDER BY id",
        (pid,),
    )
    rows = coverage.load_csv_rows(layout)
    if format == "csv":
        data = coverage.compute_coverage(entries, rows, limit=None)
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["id", "kind", "file", "json_path", "source"])
        for r in data["uncovered_samples"]:
            writer.writerow([r["id"], r["kind"], r["file"], r["json_path"], r["source"]])
        return Response(
            content="\ufeff" + buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="project_{pid}_uncovered.csv"'},
        )
    return coverage.compute_coverage(entries, rows, limit=max(0, limit))


@router.post("/{pid}/runtime/sync-csv")
def runtime_sync_csv(pid: int, req: CsvReq):
    project = _project(pid)
    layout = _layout(project)
    try:
        return hendrix.sync_csv(
            layout, _project_rows(pid), lang_column=req.lang_column, dry_run=req.dry_run
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/runtime/install")
def runtime_install(pid: int, req: InstallReq):
    project = _project(pid)
    layout = _layout(project)
    settings = db.get_settings()
    installer = hendrix.find_installer(settings)
    plugin = hendrix.find_plugin(settings)
    if installer is None:
        raise HTTPException(400, t("找不到 RPG Maker 工具安装器，请在设置中填写路径"))
    if plugin is None:
        raise HTTPException(400, t("找不到 Hendrix_Localization.js，请在设置中填写本机插件路径"))

    csv_result = None
    csv_error = ""
    try:
        csv_result = hendrix.sync_csv(
            layout, _project_rows(pid), lang_column=req.lang_column, dry_run=req.dry_run
        )
    except ValueError as exc:
        csv_error = str(exc)

    args = hendrix.build_install_args(
        layout,
        plugin,
        settings,
        {
            "lang_column": req.lang_column,
            "default_language": req.default_language,
            "partial_matching": req.partial_matching,
            "use_cache": req.use_cache,
            "install_name_window": req.install_name_window,
            "force": req.force,
            "reset_config": req.reset_config,
            "dry_run": req.dry_run,
        },
    )
    result = hendrix.run_installer(installer, args)
    result.update(
        {
            "csv": csv_result,
            "csv_error": csv_error,
            "dry_run": req.dry_run,
            "installer": str(installer),
        }
    )
    return result


@router.post("/{pid}/runtime/check")
def runtime_check(pid: int):
    project = _project(pid)
    layout = _layout(project)
    settings = db.get_settings()
    installer = hendrix.find_installer(settings)
    if installer is None:
        raise HTTPException(400, t("找不到 RPG Maker 工具安装器，请在设置中填写路径"))
    return hendrix.installer_status(installer, layout)


@router.post("/{pid}/runtime/uninstall")
def runtime_uninstall(pid: int, req: UninstallReq):
    project = _project(pid)
    layout = _layout(project)
    settings = db.get_settings()
    installer = hendrix.find_installer(settings)
    if installer is None:
        raise HTTPException(400, t("找不到 RPG Maker 工具安装器，请在设置中填写路径"))
    result = hendrix.installer_uninstall(
        installer, layout, dry_run=req.dry_run, restore_config=req.restore_config
    )
    if not result["ok"]:
        raise HTTPException(400, result["log"] or "卸载失败")
    return result
