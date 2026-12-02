"""Sterowanie ekranem, myszką i klawiaturą Windows."""

from .controller import ComputerController
from .screen import ScreenCapture
from .windows import WindowManager

__all__ = ["ComputerController", "ScreenCapture", "WindowManager"]
