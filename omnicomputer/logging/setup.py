"""Logowanie do pliku i konsoli, współdzielone przez wszystkie moduły."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_CONFIGURED = False
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-28s | %(message)s"


class SafeStreamHandler(logging.StreamHandler):
    """Nie wywala się, gdy capture stdout pytest zamknie strumień przed wątkiem agenta."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            super().emit(record)
        except (ValueError, OSError, TypeError):
            pass


def setup_logging(log_dir: Path, level: str = "INFO") -> logging.Logger:
    global _CONFIGURED
    root = logging.getLogger("omnicomputer")
    if _CONFIGURED:
        return root

    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.propagate = False
    fmt = logging.Formatter(_FORMAT)

    stream = SafeStreamHandler()
    stream.setFormatter(fmt)
    root.addHandler(stream)

    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "omnicomputer.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    except OSError:
        root.warning("Nie udało się otworzyć pliku logu w %s", log_dir)

    _CONFIGURED = True
    return root


def get_logger(name: str) -> logging.Logger:
    if not name.startswith("omnicomputer"):
        name = f"omnicomputer.{name}"
    return logging.getLogger(name)


def reset_logging() -> None:
    """Tylko dla testów."""
    global _CONFIGURED
    root = logging.getLogger("omnicomputer")
    for handler in list(root.handlers):
        handler.close()
        root.removeHandler(handler)
    _CONFIGURED = False
