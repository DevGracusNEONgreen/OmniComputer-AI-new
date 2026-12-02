"""Narzędzia MCP: status, wynik zadania i awaryjne zatrzymanie."""

from __future__ import annotations

import json

from mcp.server.fastmcp.exceptions import ToolError


def register(mcp, ctx) -> None:
    @mcp.tool()
    def get_computer_status() -> str:
        """Zwraca stan komputera i agenta: czy działa, uprawnienia, ekran, oczekujące zgody."""
        return json.dumps(ctx.status(), ensure_ascii=False, indent=2, default=str)

    @mcp.tool()
    def get_task_result(task_id: str) -> str:
        """Zwraca wynik i postęp zadania agenta po jego identyfikatorze."""
        assert ctx.services.engine
        try:
            task = ctx.services.engine.get_task(task_id)
        except KeyError as exc:
            raise ToolError(f"Nie znaleziono zadania {task_id}") from exc
        ctx.audit("bridge.task_result", params={"task_id": task_id})
        return json.dumps(task.to_dict(), ensure_ascii=False, indent=2, default=str)

    @mcp.tool()
    def emergency_stop() -> str:
        """NATYCHMIAST zatrzymuje agenta i blokuje wszystkie akcje (bez zgody)."""
        assert ctx.services.engine
        result = ctx.services.engine.emergency_stop(actor="bridge", reason="MCP emergency_stop tool")
        return json.dumps({"emergency_stop": True, **result}, ensure_ascii=False, default=str)
