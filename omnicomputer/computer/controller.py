"""Jednolity, audytowany punkt dostępu do ekranu, myszy i klawiatury."""

from __future__ import annotations

import ctypes
from typing import Any

from PIL import Image

from ..config import Settings
from ..logging import get_logger
from ..security.audit import AuditLog
from ..security.permissions import PermissionManager
from ..vision.analyzer import VisionAnalyzer
from ..vision.ocr import OCRUnavailable, recognize_image
from . import win32_input
from .screen import ScreenCapture
from .windows import WindowManager

log = get_logger("computer.controller")


class ComputerController:
    def __init__(self, settings: Settings, permissions: PermissionManager, audit: AuditLog):
        self.settings = settings
        self.permissions = permissions
        self.audit = audit
        self.screen = ScreenCapture(settings)
        self.windows_api = WindowManager()

    # ---------- ekran ----------
    def screenshot(
        self,
        region: dict[str, int] | None = None,
        scale: float = 1.0,
        fmt: str = "JPEG",
        quality: int = 80,
        save: bool = True,
        name: str | None = None,
        actor: str = "local",
    ) -> dict[str, Any]:
        self.permissions.check("screenshot", {"region": region}, actor=actor)
        payload = self.screen.capture_payload(region=region, scale=scale, fmt=fmt, quality=quality, save=save, name=name)
        self.audit.record(
            "computer.screenshot",
            params={"region": region, "scale": scale},
            result={"path": payload["path"], "width": payload["width"], "height": payload["height"]},
            actor=actor,
        )
        return payload

    def screen_info(self, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("screen_info", actor=actor)
        info = self.screen.info()
        self.audit.record("computer.screen_info", result={"monitors": len(info.get("monitors", []))}, actor=actor)
        return info

    def screen_text(self, region: dict[str, int] | None = None, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("screen_text", {"region": region}, actor=actor)
        image: Image.Image = self.screen.capture(region=region)
        try:
            result = recognize_image(image, self.settings.ocr_language)
            payload = {"available": True, **result.to_dict()}
            status = "ok"
        except OCRUnavailable as exc:
            payload = {
                "available": False,
                "error": str(exc),
                "visual_regions": VisionAnalyzer.text_regions(image)[:30],
            }
            status = "partial"
        self.audit.record(
            "computer.screen_text", params={"region": region},
            result={"available": payload["available"], "chars": len(payload.get("text", ""))},
            status=status, actor=actor,
        )
        return payload

    def analyze(self, before_b64: str, after_b64: str, threshold: int = 18, actor: str = "local") -> dict[str, Any]:
        from .screen import base64_to_image

        self.permissions.check("analyze", actor=actor)
        result = VisionAnalyzer.diff(base64_to_image(before_b64), base64_to_image(after_b64), threshold)
        self.audit.record("vision.diff", params={"threshold": threshold}, result=result, actor=actor)
        return result

    def locate(
        self,
        template_b64: str,
        threshold: float = 0.85,
        actor: str = "local",
        region: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        from .screen import base64_to_image

        self.permissions.check("find_image", actor=actor)
        image = self.screen.capture()
        result = VisionAnalyzer.locate(base64_to_image(template_b64), image, threshold)
        if region:
            result["center"] = {
                "x": result["center"]["x"] + region.get("left", 0),
                "y": result["center"]["y"] + region.get("top", 0),
            }
        self.audit.record("vision.locate", params={"threshold": threshold}, result=result, actor=actor)
        return result

    # ---------- okna ----------
    def windows(self, actor: str = "local") -> list[dict[str, Any]]:
        self.permissions.check("windows", actor=actor)
        items = self.windows_api.list_windows()
        self.audit.record("computer.windows", result={"count": len(items)}, actor=actor)
        return items

    def focus(self, hwnd: int, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("windows", {"hwnd": hwnd}, actor=actor)
        result = self.windows_api.focus(hwnd)
        self.audit.record("computer.focus_window", params={"hwnd": hwnd}, result=result, actor=actor)
        return result

    def close_window(self, hwnd: int, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("close_window", {"hwnd": hwnd}, actor=actor)
        ok = self.windows_api.close(hwnd)
        self.audit.record("computer.close_window", params={"hwnd": hwnd}, result={"posted": ok}, risk="medium", actor=actor)
        return {"hwnd": hwnd, "close_requested": ok}

    # ---------- mysz / klawiatura ----------
    def mouse(
        self,
        action: str,
        x: int | None = None,
        y: int | None = None,
        button: str = "left",
        amount: int = 0,
        actor: str = "local",
    ) -> dict[str, Any]:
        params = {"action": action, "x": x, "y": y, "button": button, "amount": amount}
        self.permissions.check("mouse", params, actor=actor)
        action = action.lower()
        if action in {"move", "click", "double_click", "right_click"}:
            if x is None or y is None:
                raise ValueError("x i y są wymagane dla ruchu/kliknięcia")
            user32 = ctypes.windll.user32
            if not (0 <= x <= user32.GetSystemMetrics(0) and 0 <= y <= user32.GetSystemMetrics(1)):
                raise ValueError(f"Współrzędne ({x},{y}) są poza ekranem")
        if action == "move":
            pos = win32_input.move_to(x, y)  # type: ignore[arg-type]
            result = {"action": action, "position": pos}
        elif action == "click":
            win32_input.click(button, x, y)
            result = {"action": action, "position": win32_input.get_cursor_pos(), "button": button}
        elif action == "double_click":
            win32_input.double_click(x, y)  # type: ignore[arg-type]
            result = {"action": action, "position": (x, y)}
        elif action == "right_click":
            win32_input.click("right", x, y)
            result = {"action": action, "position": (x, y), "button": "right"}
        elif action == "scroll":
            win32_input.scroll(amount, x, y)
            result = {"action": action, "amount": amount, "position": win32_input.get_cursor_pos()}
        else:
            raise ValueError(f"Nieznana akcja myszy: {action}")
        self.audit.record(
            "computer.mouse", category="input", params=params,
            result=result, risk="medium", actor=actor, approved_by=actor,
        )
        return result

    def keyboard(
        self,
        action: str,
        text: str = "",
        keys: str | list[str] | None = None,
        actor: str = "local",
    ) -> dict[str, Any]:
        params = {"action": action, "keys": keys, "chars": len(text)}
        self.permissions.check("keyboard", params, actor=actor)
        action = action.lower()
        if action == "type":
            count = win32_input.type_text(text)
            result = {"action": action, "chars": count}
        elif action in {"press", "hotkey"}:
            if not keys:
                raise ValueError("keys jest wymagane dla press/hotkey")
            win32_input.press(keys)
            result = {"action": action, "keys": keys}
        elif action == "release_all":
            win32_input.release_all()
            result = {"action": action, "released": True}
        else:
            raise ValueError(f"Nieznana akcja klawiatury: {action}")
        self.audit.record(
            "computer.keyboard", category="input", params=params,
            result=result, risk="medium", actor=actor, approved_by=actor,
        )
        return result

    def release_modifiers(self) -> None:
        """Zabezpieczenie Emergency Stop — zwalnia klawisze bez sprawdzania uprawnień."""
        win32_input.release_all()
