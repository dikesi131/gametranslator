"""敏感配置（LLM API Key）存储。

优先使用系统密钥链（安装 keyring 且后端可用时）；否则回退到用户数据目录的
secrets.json（权限 0600，不写入 config.json / SQLite settings 表）。
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path

SERVICE_NAME = "GameTranslator"
SECRET_NAMES = ("llm_api_key",)


def _keyring():
    mode = (os.environ.get("GT_SECRET_BACKEND") or "").strip().lower()
    if mode == "file":
        return None
    # Linux 无桌面会话/无 Secret Service 时 keyring 探测可能长时间阻塞甚至卡住启动；
    # 默认使用 0600 fallback 文件，需要系统密钥链时显式设置 GT_SECRET_BACKEND=keyring。
    if sys.platform.startswith("linux") and mode != "keyring":
        return None
    try:
        import keyring

        backend = keyring.get_keyring()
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


def _remove_file_key(name: str) -> None:
    data = _read_file()
    if name not in data:
        return
    data.pop(name, None)
    if data:
        _write_file(data)
    else:
        path = _fallback_path()
        with contextlib.suppress(OSError):
            path.unlink()


def get_secret(name: str) -> str:
    kr = _keyring()
    if kr is not None:
        value = None
        try:
            value = kr.get_password(SERVICE_NAME, name)
        except Exception:
            value = None
        if value is not None:
            return str(value)
        # 兼容旧版：把 fallback 文件里的 key 迁移到 keyring 后清理明文
        legacy = _read_file().get(name)
        if legacy:
            try:
                kr.set_password(SERVICE_NAME, name, str(legacy))
                _remove_file_key(name)
                return str(legacy)
            except Exception:
                pass
        return ""
    data = _read_file()
    return str(data.get(name) or "")


def set_secret(name: str, value: str) -> None:
    value = str(value or "")
    if not value:
        delete_secret(name)
        return
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(SERVICE_NAME, name, value)
        except Exception:
            pass
        else:
            # keyring 写入成功时不保留明文 fallback 文件
            _remove_file_key(name)
            return
    data = _read_file()
    data[name] = value
    _write_file(data)


def delete_secret(name: str) -> None:
    kr = _keyring()
    if kr is not None:
        with contextlib.suppress(Exception):
            kr.delete_password(SERVICE_NAME, name)
    _remove_file_key(name)


def mask_secret(value: str) -> str:
    value = str(value or "")
    if not value:
        return ""
    if len(value) <= 6:
        return "***"
    return value[:2] + "***" + value[-2:]
