"""Konfiguracja mostu MCP (prefiks OMNI_BRIDGE_)."""

from __future__ import annotations

from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_ALLOWED_KEYS = [
    "enter", "return", "tab", "esc", "escape", "backspace", "delete",
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
    "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
    "ctrl+a", "ctrl+c", "ctrl+s", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+y",
    "alt+f4", "alt+tab", "shift+tab",
]


class BridgeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OMNI_BRIDGE_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    host: str = "127.0.0.1"
    port: int = 8766
    mcp_path: str = "/mcp"
    require_token: bool = True
    token: str = ""  # pusty => token z konfiguracji OmniComputer AI
    auto_approve: bool = False  # NIE włączaj w produkcji
    approval_timeout_seconds: int = 300
    allowed_keys: list[str] = DEFAULT_ALLOWED_KEYS
    screenshot_scale: float = 0.75
    max_read_bytes: int = 100_000

    @field_validator("host")
    @classmethod
    def only_loopback(cls, value: str) -> str:
        if value not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Bridge MCP może nasłuchiwać wyłącznie na localhost")
        return value

    @field_validator("mcp_path")
    @classmethod
    def valid_path(cls, value: str) -> str:
        if not value.startswith("/"):
            value = "/" + value
        return value
