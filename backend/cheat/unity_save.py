"""Unity Easy Save 3 离线存档数值编辑。

- 从 Unity ``*_Data/app.info`` 读取公司/产品名；
- 在 Linux Proton 前缀（Steam ``compatdata``）的 ``AppData/LocalLow/<公司>/<产品>``
  以及原生 Unity 用户目录中发现 ``*.es3``；
- 解析严格 JSON 与 Easy Save 3 非标准内联类型写法；
- 修改时只替换数值字面量，写前自动备份并原子替换。
"""

from __future__ import annotations

import base64
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from backend.i18n import t

from . import numeric_text

BACKUP_DIR_NAME = "_translator_backups"


def _home_dir() -> Path:
    override = (os.environ.get("GT_UNITY_SAVE_HOME") or "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home()


def read_app_info(game_dir) -> tuple[str, str]:
    root = Path(game_dir)
    candidates = sorted(root.glob("*_Data/app.info"))
    if not candidates and root.name.endswith("_Data") and (root / "app.info").is_file():
        candidates = [root / "app.info"]
    for path in candidates:
        try:
            lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        except OSError:
            continue
        company = lines[0].strip() if len(lines) > 0 else ""
        product = lines[1].strip() if len(lines) > 1 else ""
        if company or product:
            return company, product
    return "", ""


def discover_save_roots(game_dir, home=None) -> list[Path]:
    home = Path(home).expanduser() if home is not None else _home_dir()
    company, product = read_app_info(game_dir)
    roots: list[Path] = []

    def add(path: Path) -> None:
        if path.is_dir():
            resolved = path.resolve()
            if resolved not in {item.resolve() for item in roots}:
                roots.append(path)

    if company and product:
        compat_bases = [
            home / ".local/share/Steam/steamapps/compatdata",
            home / ".steam/steam/steamapps/compatdata",
            home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/compatdata",
        ]
        seen_bases: set[Path] = set()
        for base in compat_bases:
            if not base.is_dir():
                continue
            resolved_base = base.resolve()
            if resolved_base in seen_bases:
                continue
            seen_bases.add(resolved_base)
            for prefix in sorted(base.iterdir()):
                if not prefix.is_dir():
                    continue
                local_low = prefix / "pfx/drive_c/users"
                if not local_low.is_dir():
                    continue
                for user_dir in sorted(local_low.iterdir()):
                    add(user_dir / "AppData/LocalLow" / company / product)
        for base in (
            home / ".config/unity3d",
            home / ".local/share/unity3d",
        ):
            add(base / company / product)
        user_profile = os.environ.get("USERPROFILE")
        if user_profile:
            add(Path(user_profile) / "AppData/LocalLow" / company / product)
    portable = sorted(Path(game_dir).glob("*.es3"))
    if portable:
        add(Path(game_dir))
    return roots


def _encode_id(path: Path) -> str:
    raw = str(path.resolve()).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_id(save_id: str) -> Path:
    if not save_id or any(ch in save_id for ch in "/\\"):
        raise ValueError(t("非法存档 ID"))
    padding = "=" * (-len(save_id) % 4)
    try:
        raw = base64.urlsafe_b64decode(save_id + padding)
        return Path(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(t("非法存档 ID")) from exc


def _iter_save_files(roots: list[Path]):
    seen: set[Path] = set()
    rows: list[tuple[Path, Path]] = []
    for root in roots:
        for path in sorted(root.rglob("*.es3")):
            if not path.is_file():
                continue
            if any(part == BACKUP_DIR_NAME for part in path.parts):
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            rows.append((path, root))
    rows.sort(key=lambda row: str(row[0]))
    return rows


def _resolve_file(game_dir, save_id: str, home=None) -> tuple[Path, Path]:
    roots = discover_save_roots(game_dir, home=home)
    target = _decode_id(save_id)
    for path, root in _iter_save_files(roots):
        if path.resolve() == target.resolve():
            return path, root
    raise ValueError(t("存档不存在或已移动，请刷新存档列表"))


def _decode_text(raw: bytes) -> tuple[str, bool]:
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        return raw.decode("utf-8-sig"), had_bom
    except UnicodeDecodeError as exc:
        raise ValueError(t("存档不是 UTF-8 文本，暂不支持: {exc}", exc=exc)) from exc


def _encode_text(text: str, had_bom: bool) -> bytes:
    return (b"\xef\xbb\xbf" if had_bom else b"") + text.encode("utf-8")


def _strict_json(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except ValueError:
        return False


def _backup_dir(path: Path) -> Path:
    return path.parent / BACKUP_DIR_NAME


def _list_backups_for(path: Path) -> list[str]:
    root = _backup_dir(path)
    if not root.is_dir():
        return []
    prefix = f"{path.name}."
    names = [
        fp.name
        for fp in root.iterdir()
        if fp.is_file() and fp.name.startswith(prefix) and fp.name.endswith(".bak")
    ]
    return sorted(names, reverse=True)


def _make_backup(path: Path, raw: bytes) -> str:
    root = _backup_dir(path)
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    name = f"{path.name}.{stamp}.bak"
    (root / name).write_bytes(raw)
    return name


def _atomic_write(path: Path, data: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _build_detail(path: Path, root: Path) -> dict:
    raw = path.read_bytes()
    text, _had_bom = _decode_text(raw)
    fields = numeric_text.scan_numeric_fields(text)
    st = path.stat()
    try:
        rel_path = str(path.relative_to(root))
    except ValueError:
        rel_path = path.name
    return {
        "id": _encode_id(path),
        "file": path.name,
        "rel_path": rel_path,
        "directory": str(path.parent),
        "save_root": str(root),
        "size": st.st_size,
        "mtime": st.st_mtime,
        "format": "es3-strict-json" if _strict_json(text) else "es3-lenient-json",
        "strict_json": _strict_json(text),
        "field_count": len(fields),
        "fields": numeric_text.public_fields(fields),
        "backups": _list_backups_for(path),
    }


def list_saves(game_dir, home=None) -> dict:
    company, product = read_app_info(game_dir)
    roots = discover_save_roots(game_dir, home=home)
    saves = []
    for path, root in _iter_save_files(roots):
        item = {
            "id": _encode_id(path),
            "file": path.name,
            "directory": str(path.parent),
            "save_root": str(root),
        }
        try:
            rel_path = str(path.relative_to(root))
        except ValueError:
            rel_path = path.name
        item["rel_path"] = rel_path
        try:
            st = path.stat()
            item["size"] = st.st_size
            item["mtime"] = st.st_mtime
            text, _had_bom = _decode_text(path.read_bytes())
            fields = numeric_text.scan_numeric_fields(text)
            item["format"] = "es3-strict-json" if _strict_json(text) else "es3-lenient-json"
            item["field_count"] = len(fields)
        except (OSError, ValueError) as exc:
            item["error"] = str(exc)[:300]
        saves.append(item)
    return {
        "engine": "unity",
        "company": company,
        "product": product,
        "roots": [str(root) for root in roots],
        "saves": saves,
        "notes": [
            "当前仅支持 Unity Easy Save 3 (.es3) 明文数值字段；"
            "ForestWorld 等带校验/嵌套字符串的文件与 Windows 注册表 PlayerPrefs 暂不支持。"
        ],
    }


def read_save(game_dir, save_id: str, home=None) -> dict:
    path, root = _resolve_file(game_dir, save_id, home=home)
    try:
        return _build_detail(path, root)
    except (OSError, ValueError) as exc:
        raise ValueError(t("读取存档失败: {exc}", exc=exc)) from exc


def update_save(game_dir, save_id: str, updates: dict, home=None) -> dict:
    path, root = _resolve_file(game_dir, save_id, home=home)
    try:
        raw = path.read_bytes()
        text, had_bom = _decode_text(raw)
        new_text, changed_paths = numeric_text.apply_numeric_updates(text, updates or {})
    except (OSError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    backup = ""
    if changed_paths:
        new_raw = _encode_text(new_text, had_bom)
        backup = _make_backup(path, raw)
        _atomic_write(path, new_raw)
    detail = _build_detail(path, root)
    detail["updated_paths"] = changed_paths
    if backup:
        detail["backup"] = backup
    return detail


def restore_save(game_dir, save_id: str, backup: str | None = None, home=None) -> dict:
    path, root = _resolve_file(game_dir, save_id, home=home)
    backups = _list_backups_for(path)
    if not backups:
        raise ValueError(t("没有可用于 {name} 的备份", name=path.name))
    if backup:
        if backup not in backups:
            raise ValueError(t("备份不存在: {backup}", backup=backup))
        chosen = backup
    else:
        chosen = backups[0]
    backup_path = _backup_dir(path) / chosen
    backup_raw = backup_path.read_bytes()
    safety = ""
    if path.is_file():
        safety = _make_backup(path, path.read_bytes())
    _atomic_write(path, backup_raw)
    detail = _build_detail(path, root)
    detail["restored_from"] = chosen
    detail["safety_backup"] = safety
    return detail
