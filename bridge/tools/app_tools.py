"""Narzędzia MCP: uruchamianie aplikacji z allowlisty."""

from __future__ import annotations

import json

from mcp.server.fastmcp.exceptions import ToolError


def register(mcp, ctx) -> None:
    @mcp.tool()
    def open_application(name: str, args: list[str] | None = None) -> str:
        """Uruchamia dozwoloną aplikację Windows po zatwierdzeniu (np. notepad, calculator)."""
        assert ctx.services.permissions
        name = name.strip().casefold()
        if name not in ctx.services.permissions.allowlist:
            raise ToolError(
                f"Aplikacja '{name}' nie jest na allowliście. "
                f"Dozwolone: {', '.join(sorted(ctx.services.permissions.allowlist))}"
            )
        ctx.approve("launch_app", f"Uruchomić aplikację {name}?", {"name": name, "args": args or []}, risk="medium")
        assert ctx.services.launcher
        result = ctx.services.launcher.launch(name, args or [], actor="bridge", approved_by="user")
        return json.dumps(result, ensure_ascii=False)
