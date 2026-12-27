"""Application logging.

Logs are written to ``Logs/sonuai.log`` (rotating) and to the console during
development.  A redacting filter removes common credential shapes before
anything reaches disk; secrets must never be logged.
"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterable, Optional

from app.core.paths import PortablePaths

_LOGGER_NAME = "sonuai"

# Deliberately conservative patterns: keys, tokens, passwords in URLs, and
# bearer headers.  Redaction is one-directional and never throws.
_REDACT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)((?:api[_-]?key|apikey|secret|token|password|passwd|pwd)[\"']?\s*[:=]\s*[\"']?)([^\"'\s,;}]{4,})"), r"\1***REDACTED***"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-+/=]{8,}"), "Bearer ***REDACTED***"),
    (re.compile(r"(?i)(sk-[A-Za-z0-9]{16,})"), "***REDACTED***"),
    (re.compile(r"(?i)(ghp_[A-Za-z0-9]{20,})"), "***REDACTED***"),
    (re.compile(r"(?i)(-----BEGIN [A-Z ]*PRIVATE KEY-----)"), "***REDACTED***"),
]


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
            redacted = message
            for pattern, replacement in _REDACT_PATTERNS:
                redacted = pattern.sub(replacement, redacted)
            if redacted != message:
                record.msg = redacted
                record.args = ()
        except Exception:
            # Logging must never break the application.
            pass
        return True


def redact_text(text: str) -> str:
    result = text
    for pattern, replacement in _REDACT_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def setup_logging(paths: PortablePaths, level: int = logging.INFO, console: bool = True) -> logging.Logger:
    paths.logs.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False

    if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):
        file_handler = RotatingFileHandler(
            paths.logs / "sonuai.log",
            maxBytes=8 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        )
        file_handler.addFilter(RedactingFilter())
        logger.addHandler(file_handler)

    if console and not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in logger.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(logging.Formatter("%(levelname)s | %(name)s | %(message)s"))
        stream.addFilter(RedactingFilter())
        logger.addHandler(stream)

    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    if not name or name == _LOGGER_NAME:
        return logging.getLogger(_LOGGER_NAME)
    if name.startswith(_LOGGER_NAME + "."):
        return logging.getLogger(name)
    return logging.getLogger(f"{_LOGGER_NAME}.{name}")


def list_log_files(paths: PortablePaths) -> Iterable[Path]:
    if not paths.logs.exists():
        return []
    return sorted(paths.logs.glob("*.log*"), key=lambda p: p.stat().st_mtime, reverse=True)
