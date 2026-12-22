"""Structured logging setup ensuring secrets/credentials are never logged."""

from __future__ import annotations

import logging
import re
import sys

_REDACT_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(bot)[0-9]{6,}:[A-Za-z0-9_-]{20,}"), r"\1[REDACTED]"),
    (re.compile(r"(password[\"':=\s]+)[^\s,;\"']+", re.IGNORECASE), r"\1[REDACTED]"),
]


class SecretRedactingFilter(logging.Filter):
    """Sanitizes accidental bearer tokens, bot tokens, or passwords in log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            msg = record.msg
            for pattern, repl in _REDACT_PATTERNS:
                msg = pattern.sub(repl, msg)
            record.msg = msg
        if record.args:
            sanitized = []
            for arg in record.args if isinstance(record.args, tuple) else (record.args,):
                if isinstance(arg, str):
                    for pattern, repl in _REDACT_PATTERNS:
                        arg = pattern.sub(repl, arg)
                sanitized.append(arg)
            record.args = tuple(sanitized)
        return True


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root structured logging for the backend service."""
    root = logging.getLogger()
    if root.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactingFilter())
    root.addHandler(handler)
    root.setLevel(level)
