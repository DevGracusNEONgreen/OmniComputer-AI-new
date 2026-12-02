"""Fizyczny przycisk Emergency Stop: Ctrl+Alt+Shift+O (Win32 RegisterHotKey)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable

from ..logging import get_logger

log = get_logger("security.hotkey")

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
VK_O = 0x4F


class EmergencyHotkey:
    """Rejestruje globalny skrót w dedykowanym wątku z własną kolejką komunikatów."""

    def __init__(self, callback: Callable[[], None]):
        self.callback = callback
        self._thread_id: int | None = None
        self._thread = None
        self._running = False

    def start(self) -> bool:
        import threading

        if self._running:
            return True
        if not hasattr(ctypes, "windll"):
            return False

        def loop() -> None:
            user32 = ctypes.windll.user32
            self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            ok = user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_SHIFT, VK_O)
            if not ok:
                log.warning("Nie udało się zarejestrować skrótu Emergency Stop (może być zajęty)")
                return
            msg = wintypes.MSG()
            self._running = True
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    log.warning("Wywołano Emergency Stop skrótem Ctrl+Alt+Shift+O")
                    try:
                        self.callback()
                    except Exception:
                        log.exception("Błąd w callbacku Emergency Stop")
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            user32.UnregisterHotKey(None, 1)
            self._running = False

        self._thread = threading.Thread(target=loop, name="omni-emergency-hotkey", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._thread_id and hasattr(ctypes, "windll"):
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._running = False

    def status(self) -> dict[str, object]:
        return {"hotkey": "Ctrl+Alt+Shift+O", "running": self._running}
