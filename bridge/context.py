"""Kontekst narzędzi mostu: zgody, audyt i sprawdzanie uprawnień."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from mcp.server.fastmcp.exceptions import ToolError

if TYPE_CHECKING:
    from omnicomputer.api.deps import Services
from .config import BridgeSettings


class BridgeContext:
    """Wszystkie narzędzia MCP przechodzą przez ten strażnik."""

    def __init__(self, services: Services, settings: BridgeSettings | None = None):
        self.services = services
        self.settings = settings or BridgeSettings()

    # ---------- stan ----------
    def status(self) -> dict[str, Any]:
        services = self.services
        assert services.permissions and services.engine and services.launcher
        return {
            "platform": "Windows",
            "agent_running": services.permissions.agent_running,
            "input_enabled": services.permissions.input_enabled,
            "browser_enabled": services.permissions.browser_enabled,
            "emergency_stop": services.permissions.emergency_stop_active,
            "require_approval": not self.settings.auto_approve,
            "approval_timeout_seconds": self.settings.approval_timeout_seconds,
            "pending_approvals": services.permissions.pending_approvals(),
            "allowed_applications": list(services.permissions.allowlist.keys()),
            "allowed_keys": self.settings.allowed_keys,
            "allowed_root": str(services.settings.workspace_dir),
            "screen": services.computer.screen.info() if services.computer else {},
            "active_tasks": services.engine.active_tasks(),
        }

    # ---------- bramki ----------
    def ready(self) -> None:
        assert self.services.permissions
        if self.services.permissions.emergency_stop_active:
            raise ToolError("Emergency Stop jest aktywny. Użyj panelu OmniComputer, aby wznowić agenta.")
        if not self.services.permissions.agent_running:
            raise ToolError("Agent nie jest uruchomiony. Naciśnij 'Start Agent' w panelu OmniComputer AI.")

    def approve(
        self,
        action: str,
        description: str,
        params: dict[str, Any] | None = None,
        risk: str = "high",
    ) -> None:
        """Żąda lokalnej zgody. Bez niej żadna akcja zmieniająca komputer nie dochodzi do skutku."""
        assert self.services.permissions and self.services.audit
        self.ready()
        if self.settings.auto_approve:
            self.services.audit.record(
                "bridge.auto_approved",
                category="destructive",
                params={"action": action, "description": description},
                status="warning",
                risk="high",
                actor="bridge",
            )
            return
        request = self.services.permissions.request_approval(
            action, description, params or {}, risk=risk, actor="bridge"
        )
        approved = self.services.permissions.wait_for_approval(
            request, timeout=self.settings.approval_timeout_seconds
        )
        if not approved:
            raise ToolError(
                f"Odrzucono lub upłynął czas oczekiwania na zgodę dla: {description}. "
                "Zatwierdź operację w panelu OmniComputer AI (Uprawnienia)."
            )

    def audit(self, action: str, **kwargs: Any) -> None:
        if self.services.audit:
            self.services.audit.record(action, actor="bridge", **kwargs)
