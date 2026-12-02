"""Natywne sterowanie myszką i klawiaturą przez Win32 SendInput (bez zależności)."""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Iterable

if not hasattr(ctypes, "windll"):
    raise RuntimeError("win32_input wymaga systemu Windows")

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK: dict[str, int] = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D,
    "shift": 0x10, "ctrl": 0x11, "control": 0x11, "alt": 0x12,
    "esc": 0x1B, "escape": 0x1B, "space": 0x20, "pageup": 0x21,
    "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "delete": 0x2E, "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
    "numlock": 0x90, "scrolllock": 0x91, "pause": 0x13,
}
MODIFIER_KEYS = {"shift", "ctrl", "control", "alt", "win", "lwin", "rwin"}
EXTENDED_KEYS = {0x25, 0x26, 0x27, 0x28, 0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E, 0x90}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


assert ctypes.sizeof(INPUT) in (28, 40), f"Nieoczekiwany rozmiar INPUT: {ctypes.sizeof(INPUT)}"


def make_dpi_aware() -> None:
    """Ustawia świadomość DPI, aby współrzędne odpowiadały pikselom screenshotu."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwarenessContext(-4)  # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def _send(*inputs: INPUT) -> None:
    if not inputs:
        return
    array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError(ctypes.get_last_error(), f"SendInput wysłał {sent}/{len(inputs)} zdarzeń")


def _mouse_input(flags: int, data: int = 0) -> INPUT:
    item = INPUT()
    item.type = INPUT_MOUSE
    item.u.mi.dwFlags = flags
    item.u.mi.mouseData = data
    return item


def _key_input(vk: int, scan: int = 0, flags: int = 0) -> INPUT:
    item = INPUT()
    item.type = INPUT_KEYBOARD
    item.u.ki.wVk = vk
    item.u.ki.wScan = scan
    item.u.ki.dwFlags = flags | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_KEYS and not flags & KEYEVENTF_UNICODE else 0)
    return item


def move_to(x: int, y: int) -> tuple[int, int]:
    if not user32.SetCursorPos(int(x), int(y)):
        raise OSError(ctypes.get_last_error(), "SetCursorPos nie powiodło się")
    return get_cursor_pos()


def get_cursor_pos() -> tuple[int, int]:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return int(point.x), int(point.y)


def click(button: str = "left", x: int | None = None, y: int | None = None) -> None:
    if x is not None and y is not None:
        move_to(x, y)
    table = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
        "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
    }
    if button not in table:
        raise ValueError(f"Nieznany przycisk myszy: {button}")
    down, up = table[button]
    _send(_mouse_input(down), _mouse_input(up))


def double_click(x: int, y: int) -> None:
    move_to(x, y)
    click()
    time.sleep(0.08)
    click()


def scroll(amount: int, x: int | None = None, y: int | None = None) -> None:
    if x is not None and y is not None:
        move_to(x, y)
    steps = 1 if amount >= 0 else -1
    delta = 120 * steps
    _send(_mouse_input(MOUSEEVENTF_WHEEL, delta))


def _resolve_key(token: str) -> tuple[int, bool]:
    key = token.strip().lower()
    if key in VK:
        return VK[key], key in MODIFIER_KEYS
    if len(key) == 1 and key.isalnum():
        return ord(key.upper()), False
    raise ValueError(f"Nieznany klawisz: {token}")


def press(keys: str | Iterable[str]) -> None:
    """Naciśnięcie kombinacji, np. 'ctrl+s', 'alt+f4', ['ctrl','shift','esc']."""
    if isinstance(keys, str):
        tokens = [p.strip() for p in keys.split("+") if p.strip()]
    else:
        tokens = [str(p).strip() for p in keys if str(p).strip()]
    resolved = [_resolve_key(t) for t in tokens]
    for vk, _ in resolved:
        _send(_key_input(vk))
    for vk, _ in reversed(resolved):
        _send(_key_input(vk, flags=KEYEVENTF_KEYUP))


def type_text(text: str, interval: float = 0.012) -> int:
    """Wpisuje tekst jako zdarzenia Unicode (obsługuje polskie znaki)."""
    count = 0
    for char in text:
        if char == "\n":
            press("enter")
        elif char == "\t":
            press("tab")
        elif char == "\r":
            continue
        else:
            code = ord(char)
            _send(
                _key_input(0, scan=code, flags=KEYEVENTF_UNICODE),
                _key_input(0, scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
            )
        count += 1
        if interval:
            time.sleep(interval)
    return count


def release_all() -> None:
    """Zwalnia modyfikatory — używane przez Emergency Stop."""
    for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C):
        try:
            _send(_key_input(vk, flags=KEYEVENTF_KEYUP))
        except OSError:
            pass
