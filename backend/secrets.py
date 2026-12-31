"""敏感配置（LLM API Key）存储。

优先使用系统密钥链（安装 keyring 且后端可用时）；否则回退到用户数据目录的
secrets.json（权限 0600，不写入 config.json / SQLite settings 表）。
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path

SERVICE_NAME = "GameTranslator"
SECRET_NAMES = ("llm_api_key",)


def _keyring():
    if (os.environ.get("GT_SECRET_BACKEND") or "").strip().lower() == "file":
        return None
    try:
        import keyring

        backend = keyring.get_keyring()
        # fail 后端表示系统无可用 keyring，直接回退
        if backend.__class__.__name__.lower().startswith("fail"):
            return None
        return keyring
    except Exception:
        return None


def _fallback_path() -> Path:
    env = (os.environ.get("GT_SECRET_PATH") or "").strip()
    if env:
        return Path(env).expanduser()
    try:
        from . import db as dbmod

        return Path(dbmod.CONFIG_PATH).with_name("secrets.json")
    except Exception:
        from . import paths

        return paths.data_root() / "secrets.json"


def storage_backend() -> str:
    return "keyring" if _keyring() is not None else "file"


def _read_file() -> dict:
    path = _fallback_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_file(data: dict) -> None:
    path = _fallback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    with contextlib.suppress(OSError):
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    with contextlib.suppress(OSError):
        os.chmod(path, 0o600)


def get_secret(name: str) -> str:
    kr = _keyring()
    if kr is not None:
        try:
            value = kr.get_password(SERVICE_NAME, name)
            if value is not None:
                return str(value)
        except Exception:
            pass
    data = _read_file()
    return str(data.get(name) or "")


def set_secret(name: str, value: str) -> None:
    value = str(value or "")
    if not value:
        delete_secret(name)
        return
    kr = _keyring()
    if kr is not None:
        with contextlib.suppress(Exception):
            kr.set_password(SERVICE_NAME, name, value)
    data = _read_file()
    data[name] = value
    _write_file(data)


def delete_secret(name: str) -> None:
    kr = _keyring()
    if kr is not None:
        with contextlib.suppress(Exception):
            kr.delete_password(SERVICE_NAME, name)
    data = _read_file()
    if name in data:
        data.pop(name, None)
        _write_file(data)


def mask_secret(value: str) -> str:
    value = str(value or "")
    if not value:
        return ""
    if len(value) <= 6:
        return "***"
    return value[:2] + "***" + value[-2:]
