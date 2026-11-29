"""服务端文件系统浏览：供前端"新建项目"选择游戏目录。

浏览器安全模型拿不到本地目录的真实绝对路径，本地工具改由后端 API 提供目录浏览。
服务仅监听 127.0.0.1（单用户本地场景），可浏览本机目录。
"""

import string
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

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


@router.get("/list")
def list_dirs(path: str = ""):
    """path 为空 → 返回盘符/根；否则返回该目录的子目录列表（含游戏标记）"""
    if not path:
        roots = []
        if sys.platform == "win32":
            for letter in string.ascii_uppercase:
                root = Path(f"{letter}:\\")
                if root.exists():
                    roots.append({"name": f"{letter}:\\", "path": str(root), "game": None})
        else:
            roots.append({"name": "/", "path": "/", "game": None})
        return {"path": "", "parent": None, "dirs": roots}

    p = Path(path)
    if not p.is_dir():
        raise HTTPException(400, f"目录不存在: {path}")
    try:
        children = sorted(
            (c for c in p.iterdir() if c.is_dir()),
            key=lambda x: x.name.lower(),
        )
    except PermissionError as exc:
        raise HTTPException(403, f"无权访问目录: {path}") from exc
    except OSError as exc:
        raise HTTPException(400, f"读取目录失败: {exc}") from exc

    dirs = []
    for c in children:
        if c.name.startswith(SKIP_PREFIX):
            continue
        dirs.append({"name": c.name, "path": str(c), "game": _game_hint(c)})
    parent = str(p.parent) if p.parent != p else ""
    return {"path": str(p), "parent": parent, "dirs": dirs}
