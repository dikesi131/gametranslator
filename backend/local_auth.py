"""本地 API 访问保护：进程级随机 token + 来源 Host 校验。"""

from __future__ import annotations

import os
import secrets

_TOKEN = ""


def get_token() -> str:
    global _TOKEN
    if not _TOKEN:
        _TOKEN = (os.environ.get("GT_API_TOKEN") or "").strip() or secrets.token_urlsafe(24)
    return _TOKEN


def auth_enabled() -> bool:
    return (os.environ.get("GT_AUTH_DISABLED") or "").strip() != "1"


def token_matches(candidate: str) -> bool:
    if not candidate:
        return False
    return secrets.compare_digest(candidate, get_token())
