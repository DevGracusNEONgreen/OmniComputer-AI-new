"""Konfiguracja aplikacji ładowana ze zmiennych środowiskowych (prefiks OMNI_)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OMNI_",
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Sieć — twardo localhost
    host: str = Field(default="127.0.0.1", description="Adres nasłuchiwania API")
    port: int = Field(default=8765, ge=1, le=65535)

    # Uwierzytelnianie
    api_token: str = Field(default="", description="Pusty => token generowany przy starcie")

    # Bezpieczeństwo (wszystko domyślnie Wyłączone)
    input_enabled_default: bool = False
    allow_destructive: bool = False
    allow_shell: bool = False
    allow_external_share: bool = False
    browser_enabled_default: bool = False
    bridge_enabled: bool = True
    approval_timeout_seconds: int = Field(default=300, ge=10, le=3600)

    # Opcjonalny mózg LLM (OpenAI-compatible). Brak konfiguracji = planner regułowy.
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 30

    # Ścieżki
    data_dir: Path = ROOT_DIR / "data"
    workspace_dir: Path = ROOT_DIR / "workspace"
    ocr_language: str = "en-US"
    log_level: str = "INFO"

    @property
    def screenshot_dir(self) -> Path:
        return self.workspace_dir / "screenshots"

    @property
    def audit_path(self) -> Path:
        return self.data_dir / "audit.jsonl"

    @property
    def log_path(self) -> Path:
        return self.data_dir / "omnicomputer.log"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.workspace_dir, self.screenshot_dir):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings


def reset_settings_cache() -> None:
    """Pomocnicze dla testów izolujących konfigurację."""
    get_settings.cache_clear()
