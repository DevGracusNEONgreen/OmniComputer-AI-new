"""Skrót uruchamiający serwer: python scripts/run.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from omnicomputer.main import main  # noqa: E402

if __name__ == "__main__":
    main()
