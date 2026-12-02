"""Przechwytywanie ekranu (MSS) i zapis zrzutów w przestrzeni roboczej."""

from __future__ import annotations

import base64
import ctypes
import io
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image

from ..config import Settings
from .win32_input import make_dpi_aware

make_dpi_aware()


class ScreenCapture:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.settings.screenshot_dir.mkdir(parents=True, exist_ok=True)

    def info(self) -> dict[str, Any]:
        user32 = ctypes.windll.user32
        monitors = []
        try:
            import mss

            with mss.MSS() as sct:
                monitors = [
                    {
                        "left": m["left"], "top": m["top"],
                        "width": m["width"], "height": m["height"],
                        "is_primary": bool(m.get("is_primary", i == 1)),
                    }
                    for i, m in enumerate(sct.monitors)
                ]
        except Exception as exc:
            monitors = [{"error": str(exc)}]
        return {
            "monitors": monitors,
            "virtual_screen": {
                "width": user32.GetSystemMetrics(78),  # SM_CXVIRTUALSCREEN
                "height": user32.GetSystemMetrics(79),
                "left": user32.GetSystemMetrics(76),
                "top": user32.GetSystemMetrics(77),
            },
            "dpi_aware": True,
        }

    def capture(
        self,
        region: dict[str, int] | None = None,
        scale: float = 1.0,
        monitor: int = 1,
    ) -> Image.Image:
        """Zwraca obraz PIL. Region: {left, top, width, height} we współrzędnych ekranu."""
        import mss

        with mss.MSS() as sct:
            if monitor < 1 or monitor >= len(sct.monitors):
                monitor = 1
            target = dict(sct.monitors[monitor])
            image = sct.grab(target)
            frame = Image.frombytes("RGB", image.size, image.bgra, "raw", "BGRX")

        if region:
            left = max(0, int(region["left"]))
            top = max(0, int(region["top"]))
            width = max(1, int(region["width"]))
            height = max(1, int(region["height"]))
            frame = frame.crop((left, top, min(left + width, frame.width), min(top + height, frame.height)))
        if scale and scale != 1.0:
            size = (max(1, int(frame.width * scale)), max(1, int(frame.height * scale)))
            frame = frame.resize(size, Image.Resampling.LANCZOS)
        return frame

    def save(self, image: Image.Image, name: str | None = None) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = self.settings.screenshot_dir / f"{name or 'screen'}_{stamp}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, format="PNG")
        return path

    def capture_payload(
        self,
        region: dict[str, int] | None = None,
        scale: float = 1.0,
        fmt: str = "JPEG",
        quality: int = 80,
        save: bool = True,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Zwraca screenshot zakodowany base64 + metadane (lokalnie, bez wysyłania)."""
        started = time.perf_counter()
        image = self.capture(region=region, scale=scale)
        buffer = io.BytesIO()
        fmt = fmt.upper()
        if fmt == "JPEG":
            image.convert("RGB").save(buffer, format="JPEG", quality=quality)
            mime = "image/jpeg"
        else:
            image.save(buffer, format="PNG")
            mime = "image/png"
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        path = self.save(image, name=name) if save else None
        return {
            "image": encoded,
            "mime": mime,
            "width": image.width,
            "height": image.height,
            "bytes": len(buffer.getvalue()),
            "path": str(path) if path else None,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
            "captured_at": datetime.now().isoformat(timespec="seconds"),
        }


def base64_to_image(data: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
