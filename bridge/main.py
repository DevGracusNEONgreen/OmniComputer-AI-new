"""Samodzielny serwer MCP: python -m bridge.main"""

from __future__ import annotations

import argparse

import uvicorn

from omnicomputer.api.deps import create_services
from .asgi import create_bridge_app, resolve_token
from .config import BridgeSettings


def main() -> None:
    parser = argparse.ArgumentParser(description="OmniComputer Bridge — serwer MCP na localhost")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-token", action="store_true", help="WYŁĄCZA autoryzację MCP (tylko localhost)")
    args = parser.parse_args()

    settings = BridgeSettings()
    if args.host:
        settings.host = args.host
    if args.port:
        settings.port = args.port
    if args.no_token:
        settings.require_token = False

    services = create_services()
    print("=" * 68)
    print("  OmniComputer Bridge — MCP Streamable HTTP")
    print(f"  Endpoint: http://{settings.host}:{settings.port}{settings.mcp_path}")
    print(f"  Token MCP: {resolve_token(services, settings) if settings.require_token else 'WYŁĄCZONY'}")
    print("  Zgody: panel OmniComputer AI → Uprawnienia")
    print("=" * 68, flush=True)
    uvicorn.run(create_bridge_app(services, settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
