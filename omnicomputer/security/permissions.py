"""Policies bezpieczeństwa: uprawnienia, allowlista, zatwierdzania,Emergency Stop."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from ..config import Settings
from ..logging import get_logger
from .audit import AuditLog

log = get_logger("security.permissions")

DEFAULT_ALLOWLIST: dict[str, dict[str, str]] = {
    "notepad": {"command": "notepad.exe", "description": "Notatnik Windows"},
    "calculator": {"command": "calc.exe", "description": "Kalkulator Windows"},
    "explorer": {"command": "explorer.exe", "description": "Eksplorator plików"},
    "edge": {"command": "msedge.exe", "description": "Microsoft Edge"},
    "chrome": {"command": "chrome.exe", "description": "Google Chrome"},
    "firefox": {"command": "firefox.exe", "description": "Mozilla Firefox"},
    "vscode": {"command": "code.exe", "description": "Visual Studio Code"},
    "terminal": {"command": "wt.exe", "description": "Windows Terminal"},
    "settings": {"command": "ms-settings:", "description": "Ustawienia Windows"},
}

CATEGORY_BY_ACTION: dict[str, str] = {
    "screenshot": "read",
    "screen_text": "read",
    "screen_info": "read",
    "windows": "read",
    "analyze": "read",
    "file_read": "read",
    "file_list": "read",
    "find_image": "read",
    "wait": "read",
    "report": "read",
    "mouse": "input",
    "click": "input",
    "keyboard": "input",
    "type": "input",
    "press": "input",
    "launch_app": "app",
    "close_window": "app",
    "open_url": "browser",
    "browser_click": "browser",
    "browser_fill": "browser",
    "file_write": "file_write",
    "file_delete": "destructive",
    "shell": "shell",
}

RISK_BY_CATEGORY: dict[str, str] = {
    "read": "low",
    "input": "medium",
    "app": "medium",
    "browser": "medium",
    "file_write": "medium",
    "destructive": "high",
    "shell": "high",
}


def action_category(action: str) -> str:
    return CATEGORY_BY_ACTION.get(action, "unknown")


class PermissionDenied(RuntimeError):
    def __init__(self, message: str, category: str = "unknown"):
        super().__init__(message)
        self.category = category


@dataclass
class ApprovalRequest:
    id: str
    action: str
    description: str
    risk: str
    params: dict[str, Any]
    created_at: float = field(default_factory=time.time)
    event: threading.Event = field(default_factory=threading.Event)
    decision: bool | None = None
    resolved_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "action": self.action,
            "description": self.description,
            "risk": self.risk,
            "params": self.params,
            "created_at": self.created_at,
            "status": "pending" if self.decision is None else ("approved" if self.decision else "rejected"),
            "resolved_by": self.resolved_by,
        }


class PermissionManager:
    """Centralny strażnik wszystkich działań agenta."""

    def __init__(
        self,
        settings: Settings,
        audit: AuditLog,
        publish: Callable[[str, dict[str, Any]], None] | None = None,
    ):
        self.settings = settings
        self.audit = audit
        self._publish = publish
        self._lock = threading.RLock()
        self.input_enabled = bool(settings.input_enabled_default)
        self.browser_enabled = bool(settings.browser_enabled_default)
        self.agent_running = False
        self.emergency_stop_active = False
        self.allowlist: dict[str, dict[str, str]] = dict(DEFAULT_ALLOWLIST)
        self.allow_shell = bool(settings.allow_shell)
        self.allow_external_share = bool(settings.allow_external_share)
        self._approvals: dict[str, ApprovalRequest] = {}

    # ---------- stan ----------
    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "input_enabled": self.input_enabled,
                "browser_enabled": self.browser_enabled,
                "agent_running": self.agent_running,
                "emergency_stop": self.emergency_stop_active,
                "allow_shell": self.allow_shell,
                "allow_external_share": self.allow_external_share,
                "allow_destructive": self.settings.allow_destructive,
                "allowlist": self.allowlist,
                "pending_approvals": [a.to_dict() for a in self._approvals.values() if a.decision is None],
                "approval_timeout_seconds": self.settings.approval_timeout_seconds,
            }

    def set_input(self, enabled: bool, actor: str = "local") -> dict[str, Any]:
        with self._lock:
            self.input_enabled = bool(enabled)
        self.audit.record(
            "permission.input.set",
            category="read",
            params={"enabled": bool(enabled)},
            result={"input_enabled": self.input_enabled},
            risk="medium",
            actor=actor,
        )
        self._emit("permissions_changed", self.status())
        return self.status()

    def set_browser(self, enabled: bool, actor: str = "local") -> dict[str, Any]:
        with self._lock:
            self.browser_enabled = bool(enabled)
        self.audit.record(
            "permission.browser.set",
            params={"enabled": bool(enabled)},
            result={"browser_enabled": self.browser_enabled},
            risk="medium",
            actor=actor,
        )
        self._emit("permissions_changed", self.status())
        return self.status()

    def set_agent_running(self, running: bool, actor: str = "local") -> dict[str, Any]:
        with self._lock:
            if running:
                self.emergency_stop_active = False
            self.agent_running = bool(running)
        self.audit.record(
            "agent.run.set",
            params={"running": bool(running)},
            result={"agent_running": self.agent_running},
            risk="medium",
            actor=actor,
        )
        self._emit("agent_state_changed", self.status())
        return self.status()

    def emergency_stop(self, actor: str = "local", reason: str = "user request") -> dict[str, Any]:
        with self._lock:
            self.emergency_stop_active = True
            self.agent_running = False
            self.input_enabled = False
            self.browser_enabled = False
            for approval in self._approvals.values():
                if approval.decision is None:
                    approval.decision = False
                    approval.resolved_by = "emergency_stop"
                    approval.event.set()
        self.audit.record(
            "emergency_stop",
            category="destructive",
            params={"reason": reason},
            result={"stopped": True},
            status="ok",
            risk="high",
            actor=actor,
        )
        self._emit("emergency_stop", {"actor": actor, "reason": reason})
        self._emit("agent_state_changed", self.status())
        log.warning("EMERGENCY STOP wywołany przez %s: %s", actor, reason)
        return self.status()

    def resume(self, actor: str = "local") -> dict[str, Any]:
        with self._lock:
            self.emergency_stop_active = False
            self.agent_running = True
            self.input_enabled = False  # input zawsze wymaga osobnej aktywacji
        self.audit.record(
            "emergency_stop.resume",
            params={"actor": actor},
            result={"agent_running": True, "input_enabled": False},
            risk="high",
            actor=actor,
        )
        self._emit("agent_state_changed", self.status())
        return self.status()

    # ---------- sprawdzanie uprawnień ----------
    def check(self, action: str, params: dict[str, Any] | None = None, actor: str = "local") -> None:
        """Podnosi PermissionDenied, jeśli działanie nie jest dozwolone."""
        category = action_category(action)
        params = params or {}
        with self._lock:
            if self.emergency_stop_active:
                raise PermissionDenied("Emergency Stop jest aktywny — wznow agenta przed działaniem", category)
            if not self.agent_running and category in {"input", "app", "browser", "file_write", "destructive", "shell"}:
                raise PermissionDenied("Agent nie jest uruchomiony — naciśnij 'Start Agent'", category)
            if category == "input" and not self.input_enabled:
                raise PermissionDenied("Mysz i klawiatura są wyłączone — włącz je w panelu Uprawnienia", category)
            if category == "browser" and not self.browser_enabled:
                raise PermissionDenied("Kontrola przeglądarki jest wyłączona — włącz ją w panelu Uprawnienia", category)
            if category == "shell" and not self.allow_shell:
                raise PermissionDenied("Powłoka jest wyłączona. Uruchamianie dowolnych poleceń wymaga zgody i włączenia OMNI_ALLOW_SHELL", category)
            if category == "destructive" and not params.get("confirm"):
                raise PermissionDenied("Operacja destrukcyjna wymaga confirm=true", category)
            if category == "app":
                name = str(params.get("name", "")).lower()
                if name not in self.allowlist:
                    raise PermissionDenied(f"Aplikacja '{name}' nie jest na allowliście", category)

    # ---------- zatwierdzania ----------
    def request_approval(
        self,
        action: str,
        description: str,
        params: dict[str, Any] | None = None,
        risk: str | None = None,
        actor: str = "agent",
    ) -> ApprovalRequest:
        category = action_category(action)
        request = ApprovalRequest(
            id=uuid.uuid4().hex[:12],
            action=action,
            description=description,
            risk=risk or RISK_BY_CATEGORY.get(category, "medium"),
            params=params or {},
        )
        with self._lock:
            self._approvals[request.id] = request
        self.audit.record(
            "approval.requested",
            category=category,
            params={"approval_id": request.id, "action": action, "description": description},
            status="pending",
            risk=request.risk,
            actor=actor,
        )
        self._emit("approval_requested", request.to_dict())
        return request

    def resolve_approval(self, approval_id: str, approved: bool, actor: str = "local") -> ApprovalRequest:
        with self._lock:
            request = self._approvals.get(approval_id)
            if not request:
                raise KeyError(f"Nie znaleziono zatwierdzenia {approval_id}")
            if request.decision is not None:
                raise ValueError("To zatwierdzenie zostało już rozwiązane")
            request.decision = bool(approved)
            request.resolved_by = actor
            request.event.set()
        self.audit.record(
            "approval.resolved",
            category=action_category(request.action),
            params={"approval_id": approval_id, "approved": bool(approved)},
            result={"decision": bool(approved)},
            risk=request.risk,
            actor=actor,
            approved_by=actor if approved else None,
        )
        self._emit("approval_resolved", request.to_dict())
        return request

    def wait_for_approval(self, request: ApprovalRequest, timeout: int | None = None) -> bool:
        timeout = timeout or self.settings.approval_timeout_seconds
        done = request.event.wait(timeout=timeout)
        if not done:
            with self._lock:
                request.decision = False
                request.resolved_by = "timeout"
            self.audit.record(
                "approval.timeout",
                category=action_category(request.action),
                params={"approval_id": request.id},
                status="timeout",
                risk=request.risk,
            )
            self._emit("approval_resolved", request.to_dict())
        return bool(request.decision)

    def pending_approvals(self) -> list[dict[str, Any]]:
        with self._lock:
            return [a.to_dict() for a in self._approvals.values() if a.decision is None]

    def _emit(self, event_type: str, data: dict[str, Any]) -> None:
        if self._publish:
            try:
                self._publish(event_type, data)
            except Exception:  # nie przerywamy operacji z powodu UI
                log.exception("Nie udało się opublikować zdarzenia %s", event_type)
