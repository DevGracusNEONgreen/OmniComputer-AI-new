"""Integracja z oficjalnym OpenAI Secure MCP Tunnel (tunnel-client)."""

from .config import TunnelProfile
from .doctor import run_checks

__all__ = ["TunnelProfile", "run_checks"]
