"""游戏库扫描 API。"""

from fastapi import APIRouter, HTTPException

from backend.i18n import t

from .. import inventory

router = APIRouter(prefix="/api/inventory", tags=["inventory"])


@router.get("")
def scan(root: str = ""):
    if not root.strip():
        raise HTTPException(400, t("请提供要扫描的根目录"))
    try:
        return inventory.scan_root(root)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
