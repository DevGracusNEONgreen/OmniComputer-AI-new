"""Generowanie i wczytywanie lokalnego tokenu API."""

from __future__ import annotations

import os
import secrets
from pathlib import Path


def load_or_create_token(data_dir: Path, configured_token: str = "") -> str:
    """Zwraca token z konfiguracji lub tworzy bezpieczny token lokalny.

    Wygenerowany token jest zapisywany w ``data/api_token.txt`` (ignorowanym przez git)
    i drukowany w konsoli przy starcie serwera.
    """
    if configured_token:
        return configured_token

    data_dir.mkdir(parents=True, exist_ok=True)
    token_path = data_dir / "api_token.txt"
    if token_path.exists():
        existing = token_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    token = secrets.token_urlsafe(32)
    token_path.write_text(token + "\n", encoding="utf-8")
    try:
        os.chmod(token_path, 0o600)
    except OSError:
        pass  # Windows nie zawsze wspiera tryby POSIX
    return token
