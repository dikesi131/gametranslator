"""本地日志配置与敏感信息脱敏。"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from . import paths

LOGGER_NAME = "translator"
_REDACT_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "sk-***"),
    (
        re.compile(r"(?i)(authorization|api[_-]?key|x-gt-token|token)(\s*[:=]\s*)([^\s\"',}]+)"),
        r"\1\2***",
    ),
    (re.compile(r"([?&]token=)[^&\s]+"), r"\1***"),
]


def redact_text(text: str) -> str:
    value = str(text or "")
    for pattern, repl in _REDACT_PATTERNS:
        value = pattern.sub(repl, value)
    return value


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


def log_path():
    return paths.data_root() / "logs" / "translator.log"


def setup_logging() -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    target = str(log_path())
    if any(getattr(h, "baseFilename", "") == target for h in logger.handlers):
        return logger
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8")
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    logger.addHandler(handler)
    return logger


def get_logger(name: str = LOGGER_NAME) -> logging.Logger:
    return logging.getLogger(name)


def read_recent_log(max_bytes: int = 256 * 1024) -> str:
    path = log_path()
    if not path.is_file():
        return ""
    try:
        data = path.read_bytes()[-max_bytes:]
        return redact_text(data.decode("utf-8", errors="replace"))
    except OSError:
        return ""
