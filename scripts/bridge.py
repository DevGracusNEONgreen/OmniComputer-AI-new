"""Skrót uruchamiający most MCP: python scripts/bridge.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bridge.main import main  # noqa: E402

if __name__ == "__main__":
    main()
