"""OmniComputer Bridge — bezpieczny most MCP do lokalnego agenta Windows."""

from .config import BridgeSettings
from .server import create_mcp_server

__all__ = ["BridgeSettings", "create_mcp_server"]
