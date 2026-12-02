"""Kompatybilny alias architektury: ekran, mysz i klawiatura.

Implementacja znajduje się w ``omnicomputer.computer``.
"""

from omnicomputer.computer import ComputerController, ScreenCapture, WindowManager
from omnicomputer.computer import win32_input

__all__ = ["ComputerController", "ScreenCapture", "WindowManager", "win32_input"]
