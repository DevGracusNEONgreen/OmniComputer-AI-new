"""Fabryka serwera MCP (official modelcontextprotocol SDK, Streamable HTTP)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mcp.server.fastmcp import FastMCP

if TYPE_CHECKING:
    from omnicomputer.api.deps import Services
from .config import BridgeSettings
from .context import BridgeContext
from .tools import register_all

INSTRUCTIONS = (
    "OmniComputer Bridge udostępnia narzędzia kontroli lokalnego komputera Windows 11. "
    "Wszystkie operacje zmieniające komputer lub ujawniające dane (ekran, pliki) "
    "wymagają zgody użytkownika w panelu OmniComputer AI. Emergency Stop jest zawsze dostępny."
)


def create_mcp_server(services: Services, settings: BridgeSettings | None = None) -> FastMCP:
    settings = settings or BridgeSettings()
    ctx = BridgeContext(services, settings)

    mcp = FastMCP(
        name="OmniComputer Bridge",
        instructions=INSTRUCTIONS,
        host=settings.host,
        port=settings.port,
        # Wewnętrzna ścieżka to '/' — zewnętrzny URL nadaje mount w asgi.py (/mcp).
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
    )
    register_all(mcp, ctx)
    mcp.bridge_context = ctx  # udostępnione dla warstwy ASGI i testów
    return mcp


__all__ = ["create_mcp_server"]
