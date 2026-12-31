"""游戏作弊功能 API：Cheat UI 管理、RPG Maker 存档编辑与 Unity ES3 数值编辑。"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.i18n import t

from .. import db
from ..cheat import rpgmaker as cheat_rpgmaker
from ..cheat import save as cheat_save
from ..cheat import unity_save as cheat_unity_save

router = APIRouter(prefix="/api/projects", tags=["cheat"])


class CheatInstallReq(BaseModel):
    dry_run: bool = False
    force: bool = False


class CheatUninstallReq(BaseModel):
    dry_run: bool = False
    force: bool = False


class SaveEditReq(BaseModel):
    gold: int | None = None
    items: dict[str, int] | None = None
    weapons: dict[str, int] | None = None
    armors: dict[str, int] | None = None
    switches: dict[str, bool] | None = None
    variables: dict[str, int] | None = None


class SaveRestoreReq(BaseModel):
    backup: str | None = None


class NumericEditReq(BaseModel):
    updates: dict[str, object] = Field(default_factory=dict)


def _project(pid: int):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, t("项目不存在"))
    if not str(p.get("engine", "")).startswith("rpgmaker-"):
        raise HTTPException(400, t("作弊功能当前仅支持 RPG Maker MV/MZ 项目"))
    return p


def _unity_project(pid: int):
    p = db.query_one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, t("项目不存在"))
    if not str(p.get("engine", "")).startswith("unity-"):
        raise HTTPException(400, t("存档数值编辑当前仅支持 Unity 项目"))
    return p


@router.get("/{pid}/cheat/status")
def cheat_status(pid: int):
    project = _project(pid)
    try:
        return cheat_rpgmaker.cheat_status(project["game_dir"], db.get_settings())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/cheat/install")
def cheat_install(pid: int, req: CheatInstallReq):
    project = _project(pid)
    try:
        return cheat_rpgmaker.install_cheat(
            project["game_dir"], db.get_settings(), dry_run=req.dry_run, force=req.force
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/cheat/uninstall")
def cheat_uninstall(pid: int, req: CheatUninstallReq):
    project = _project(pid)
    try:
        return cheat_rpgmaker.uninstall_cheat(
            project["game_dir"], db.get_settings(), dry_run=req.dry_run, force=req.force
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/cheat/saves")
def cheat_saves(pid: int):
    project = _project(pid)
    try:
        return cheat_save.list_saves(project["game_dir"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/cheat/saves/{slot}")
def cheat_save_read(pid: int, slot: str):
    project = _project(pid)
    try:
        return cheat_save.read_save(project["game_dir"], slot)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/{pid}/cheat/saves/{slot}")
def cheat_save_update(pid: int, slot: str, req: SaveEditReq):
    project = _project(pid)
    try:
        return cheat_save.update_save(project["game_dir"], slot, req.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/cheat/saves/{slot}/restore")
def cheat_save_restore(pid: int, slot: str, req: SaveRestoreReq):
    project = _project(pid)
    try:
        return cheat_save.restore_save(project["game_dir"], slot, req.backup)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/cheat/numeric/saves")
def cheat_numeric_saves(pid: int):
    project = _unity_project(pid)
    try:
        return cheat_unity_save.list_saves(project["game_dir"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/{pid}/cheat/numeric/saves/{save_id}")
def cheat_numeric_save_read(pid: int, save_id: str):
    project = _unity_project(pid)
    try:
        return cheat_unity_save.read_save(project["game_dir"], save_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/{pid}/cheat/numeric/saves/{save_id}")
def cheat_numeric_save_update(pid: int, save_id: str, req: NumericEditReq):
    project = _unity_project(pid)
    try:
        return cheat_unity_save.update_save(project["game_dir"], save_id, req.updates)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{pid}/cheat/numeric/saves/{save_id}/restore")
def cheat_numeric_save_restore(pid: int, save_id: str, req: SaveRestoreReq):
    project = _unity_project(pid)
    try:
        return cheat_unity_save.restore_save(project["game_dir"], save_id, req.backup)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
