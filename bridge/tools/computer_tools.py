"""Narzędzia MCP: ekran, mysz i klawiatura (wszystkie zmiany po zatwierdzeniu)."""

from __future__ import annotations

import base64
import json

from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.fastmcp.utilities.types import Image


def register(mcp, ctx) -> None:
    @mcp.tool()
    def get_screen() -> Image:
        """Pobiera zrzut ekranu. Wymaga zgody, ponieważ obraz trafia do zewnętrznego klienta AI."""
        ctx.approve(
            "screenshot",
            "Udostępnić zrzut ekranu klientowi AI? Obraz zostanie wysłany poza ten komputer.",
            {"target": "external-ai-client"},
            risk="high",
        )
        assert ctx.services.computer
        payload = ctx.services.computer.screenshot(
            scale=ctx.settings.screenshot_scale, fmt="JPEG", quality=80, save=True, name="mcp"
        )
        ctx.audit("bridge.screen.shared", params={"path": payload["path"]}, risk="high")
        return Image(data=base64.b64decode(payload["image"]), format="jpeg")

    @mcp.tool()
    def mouse_click(x: int, y: int, button: str = "left") -> str:
        """Klika w podane współrzędne ekranu po zatwierdzeniu przez użytkownika."""
        ctx.approve("mouse", f"Kliknąć myszą w ({x}, {y}) przyciskiem {button}?", {"x": x, "y": y, "button": button})
        assert ctx.services.computer
        result = ctx.services.computer.mouse("click", x=x, y=y, button=button)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    def keyboard_press(keys: str) -> str:
        """Naciska dozwoloną kombinację klawiszy (np. enter, ctrl+s) po zatwierdzeniu."""
        allowed = {k.casefold() for k in ctx.settings.allowed_keys}
        normalized = "+".join(part.strip().casefold() for part in keys.split("+") if part.strip())
        if normalized not in allowed:
            raise ToolError(
                f"Kombinacja '{keys}' nie jest na liście dozwolonych klawiszy. "
                f"Dozwolone: {', '.join(ctx.settings.allowed_keys)}"
            )
        ctx.approve("keyboard", f"Nacisnąć klawisze {normalized}?", {"keys": normalized}, risk="medium")
        assert ctx.services.computer
        result = ctx.services.computer.keyboard("press", keys=normalized)
        return json.dumps(result, ensure_ascii=False)

    @mcp.tool()
    def type_text(text: str, target: str = "", hwnd: int = 0) -> str:
        """Wpisuje tekst po zatwierdzeniu. Opcjonalnie skupia okno po nazwie lub hwnd."""
        if not text:
            raise ToolError("Tekst nie może być pusty")
        ctx.approve(
            "type",
            f"Wpisać tekst ({len(text)} znaków) do {target or 'aktywnego okna'}? "
            f"Treść: {text[:200]}",
            {"target": target, "chars": len(text)},
            risk="medium",
        )
        assert ctx.services.computer
        if hwnd or target:
            windows = ctx.services.computer.windows(actor="bridge")
            if hwnd:
                match = next((w for w in windows if int(w["hwnd"]) == int(hwnd)), None)
            else:
                needle = target.casefold()
                match = next(
                    (w for w in windows if needle in f"{w['title']} {w['class']}".casefold()), None
                )
            if not match:
                raise ToolError(f"Nie znaleziono okna: {target or hwnd}")
            ctx.services.computer.focus(int(match["hwnd"]), actor="bridge")
        result = ctx.services.computer.keyboard("type", text=text)
        return json.dumps(result, ensure_ascii=False)
