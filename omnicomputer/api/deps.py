"""Kontener usług i autoryzacja tokenem."""

from __future__ import annotations

import hmac
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import Depends, HTTPException, Request

from ..agent import TaskEngine
from ..apps import AppLauncher
from ..browser import BrowserController
from ..computer import ComputerController
from ..config import Settings, get_settings
from ..files import FileManager
from ..memory import MemoryStore
from ..security.audit import AuditLog
from ..security.hotkey import EmergencyHotkey
from ..security.permissions import PermissionManager
from .events import EventBus


@dataclass
class Services:
    settings: Settings
    token: str
    started_at: float = field(default_factory=time.time)
    audit: AuditLog | None = None
    bus: EventBus | None = None
    permissions: PermissionManager | None = None
    computer: ComputerController | None = None
    launcher: AppLauncher | None = None
    files: FileManager | None = None
    browser: BrowserController | None = None
    memory: MemoryStore | None = None
    engine: TaskEngine | None = None
    hotkey: EmergencyHotkey | None = None

    def status(self) -> dict[str, Any]:
        import ctypes
        import platform

        from ..computer import win32_input

        assert self.permissions and self.computer
        return {
            "version": "0.1.0",
            "uptime_seconds": round(time.time() - self.started_at, 1),
            "binding": f"{self.settings.host}:{self.settings.port}",
            "platform": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python": platform.python_version(),
            "is_windows": hasattr(ctypes, "windll"),
            "agent": self.permissions.status(),
            "computer": {
                "screen": self.computer.screen.info(),
                "cursor": win32_input.get_cursor_pos(),
            },
            "active_tasks": self.engine.active_tasks() if self.engine else [],
        }


def create_services(settings: Settings | None = None, token: str = "") -> Services:
    settings = settings or get_settings()
    from ..security.tokens import load_or_create_token

    resolved_token = load_or_create_token(settings.data_dir, token or settings.api_token)
    bus = EventBus()
    audit = AuditLog(settings.audit_path)
    permissions = PermissionManager(settings, audit, publish=bus.publish)
    computer = ComputerController(settings, permissions, audit)
    launcher = AppLauncher(permissions, audit)
    files = FileManager(settings, permissions, audit)
    browser = BrowserController(settings, permissions, audit)
    memory = MemoryStore(settings.data_dir / "memory.json")

    def hotkey_callback() -> None:
        # Wywołane z wątku hotkey — wyłącznie bezpieczne zatrzymanie.
        if services.engine:
            services.engine.emergency_stop(actor="hotkey", reason="Ctrl+Alt+Shift+O")

    services = Services(
        settings=settings,
        token=resolved_token,
        audit=audit,
        bus=bus,
        permissions=permissions,
        computer=computer,
        launcher=launcher,
        files=files,
        browser=browser,
        memory=memory,
    )
    services.engine = TaskEngine(
        settings, permissions, audit, bus.publish, computer, launcher, files, browser, memory=memory
    )
    services.hotkey = EmergencyHotkey(hotkey_callback)
    return services


def get_services(request: Request) -> Services:
    return request.app.state.services


def require_auth(request: Request, services: Services = Depends(get_services)) -> Services:
    """Token w nagłówku X-API-Key lub Authorization: Bearer <token>."""
    supplied = request.headers.get("x-api-key", "")
    if not supplied:
        authorization = request.headers.get("authorization", "")
        if authorization.casefold().startswith("bearer "):
            supplied = authorization[7:].strip()
    if not supplied or not hmac.compare_digest(supplied, services.token):
        raise HTTPException(status_code=401, detail="Nieprawidłowy lub brakujący token API")
    return services
