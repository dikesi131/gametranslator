"""应用路径解析：开发布局 / PyInstaller 冻结布局 / 便携模式 / 用户数据目录。"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "GameTranslator"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _dev_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resource_root() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return _dev_root()


def resource_path(*parts: str) -> Path:
    return resource_root().joinpath(*parts)


def _platform_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / APP_NAME


def portable_mode() -> bool:
    if not is_frozen():
        return False
    exe_dir = Path(sys.executable).resolve().parent
    return (exe_dir / "portable.flag").exists()


def data_root() -> Path:
    env = (os.environ.get("GT_DATA_DIR") or "").strip()
    if env:
        return Path(env).expanduser()
    if is_frozen():
        if portable_mode():
            return Path(sys.executable).resolve().parent / "data"
        return _platform_data_dir()
    # 开发模式保持旧布局 translator/data
    return _dev_root() / "data"


def db_path() -> Path:
    env = (os.environ.get("GT_DB_PATH") or "").strip()
    if env:
        return Path(env).expanduser()
    return data_root() / "translator.db"


def config_path() -> Path:
    env = (os.environ.get("GT_CONFIG_PATH") or "").strip()
    if env:
        return Path(env).expanduser()
    if is_frozen() or (os.environ.get("GT_DATA_DIR") or "").strip():
        return data_root() / "config.json"
    # 开发模式兼容旧 translator/config.json
    return _dev_root() / "config.json"


def cache_root() -> Path:
    env = (os.environ.get("GT_CACHE_DIR") or "").strip()
    if env:
        return Path(env).expanduser()
    if is_frozen() and not portable_mode():
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            return Path(base) / APP_NAME / "cache"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Caches" / APP_NAME
        xdg = os.environ.get("XDG_CACHE_HOME")
        return (Path(xdg) if xdg else Path.home() / ".cache") / APP_NAME
    return data_root() / "cache"


def backups_root() -> Path:
    return data_root() / "backups"


def app_version() -> str:
    from . import __version__

    return __version__


def _copy_missing(src: Path, dest: Path, moved: list[str]) -> None:
    if not src.is_file() or dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    moved.append(f"{src} -> {dest}")


def migrate_legacy_layout(legacy_root=None) -> list[str]:
    """冻结版从旧布局（exe 同级 config/secrets/data）迁移到新版数据目录，不覆盖已有数据。"""
    moved: list[str] = []
    if legacy_root is not None:
        roots = [Path(legacy_root)]
    elif is_frozen():
        roots = [Path(sys.executable).resolve().parent]
    else:
        return moved
    target = data_root()
    target.mkdir(parents=True, exist_ok=True)
    for root in roots:
        if root.resolve() == target.resolve():
            continue
        for name in ("config.json", "secrets.json"):
            _copy_missing(root / name, target / name, moved)
        _copy_missing(root / "data" / "translator.db", target / "translator.db", moved)
        _copy_missing(root / "translator.db", target / "translator.db", moved)
        # 旧 config 可能在 translator/ 子目录布局中
        _copy_missing(root / "translator" / "config.json", target / "config.json", moved)
        _copy_missing(
            root / "translator" / "data" / "translator.db",
            target / "translator.db",
            moved,
        )
    return moved
