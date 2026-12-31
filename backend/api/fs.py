"""服务端文件系统浏览：供前端"新建项目"选择游戏目录。

浏览器安全模型拿不到本地目录的真实绝对路径，本地工具改由后端 API 提供目录浏览。
服务仅监听 127.0.0.1（单用户本地场景），可浏览本机目录。
"""

import string
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

from backend.i18n import t

router = APIRouter(prefix="/api/fs", tags=["fs"])

# 隐藏目录/系统目录不展示
SKIP_PREFIX = (".", "$")


def _game_hint(d: Path):
    """轻量检测目录是否像受支持的游戏（只查标志性文件是否存在，不做深度解析）"""
    if (d / "data" / "System.json").is_file() or (d / "www" / "data" / "System.json").is_file():
        return "rpgmaker-mv/mz"
    if (d / "Resources" / "data" / "project.json").is_file():
        return "pgmmv"
    return None


def _list_children(p: Path):
    try:
        children = sorted(
            (c for c in p.iterdir() if c.is_dir()),
            key=lambda x: x.name.lower(),
        )
    except PermissionError as exc:
        raise HTTPException(403, t("无权访问目录: {p}", p=p)) from exc
    except OSError as exc:
        raise HTTPException(400, t("读取目录失败: {exc}", exc=exc)) from exc

    return [
        {"name": c.name, "path": str(c), "game": _game_hint(c)}
        for c in children
        if not c.name.startswith(SKIP_PREFIX)
    ]


@router.get("/list")
def list_dirs(path: str = ""):
    """path 为空 → Windows 返回盘符列表，其他系统从用户 home 开始。"""
    if not path:
        if sys.platform == "win32":
            roots = []
            for letter in string.ascii_uppercase:
                root = Path(f"{letter}:\\")
                if root.exists():
                    roots.append({"name": f"{letter}:\\", "path": str(root), "game": None})
            return {"path": "", "parent": None, "dirs": roots}
        home = Path.home()
        return {
            "path": str(home),
            "parent": str(home.parent),
            "dirs": _list_children(home),
        }

    p = Path(path)
    if not p.is_dir():
        raise HTTPException(400, t("目录不存在: {path}", path=path))
    return {
        "path": str(p),
        "parent": str(p.parent) if p.parent != p else "",
        "dirs": _list_children(p),
    }
