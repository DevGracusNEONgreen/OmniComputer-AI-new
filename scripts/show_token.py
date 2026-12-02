"""Pokazuje lokalny token API (bez jego ujawniania w logach)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from omnicomputer.config import get_settings  # noqa: E402
from omnicomputer.security.tokens import load_or_create_token  # noqa: E402

if __name__ == "__main__":
    settings = get_settings()
    print(load_or_create_token(settings.data_dir, settings.api_token))
