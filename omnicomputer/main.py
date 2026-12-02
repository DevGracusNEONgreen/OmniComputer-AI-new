"""Punkt wejścia: python -m omnicomputer.main"""

from __future__ import annotations

import argparse
import sys

import uvicorn

from .config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="OmniComputer AI — lokalny agent komputerowy")
    parser.add_argument("--host", default=None, help="Adres (domyślnie 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Port (domyślnie 8765)")
    parser.add_argument("--reload", action="store_true", help="Autoreload dla deweloperów")
    args = parser.parse_args()

    settings = get_settings()
    host = args.host or settings.host
    port = args.port or settings.port
    if host not in {"127.0.0.1", "localhost", "::1"}:
        print("Odmowa: ze względów bezpieczeństwa API może działać tylko na localhost.", file=sys.stderr)
        raise SystemExit(2)

    uvicorn.run(
        "omnicomputer.api.app:app",
        host=host,
        port=port,
        reload=args.reload,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
