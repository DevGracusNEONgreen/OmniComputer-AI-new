"""Enumeracja i obsługa okien Windows przez Win32 API."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Any

user32 = ctypes.WinDLL("user32", use_last_error=True)
WM_CLOSE = 0x0010
SW_RESTORE = 9


class WindowManager:
    @staticmethod
    def list_windows(visible_only: bool = True) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []

        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @enum_proc_type
        def callback(hwnd: int, _: int) -> bool:
            if visible_only and not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if not length:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            class_buffer = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, class_buffer, 256)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            results.append(
                {
                    "hwnd": int(hwnd),
                    "title": buffer.value,
                    "class": class_buffer.value,
                    "pid": int(pid.value),
                    "rect": {
                        "left": rect.left, "top": rect.top,
                        "right": rect.right, "bottom": rect.bottom,
                    },
                    "visible": bool(user32.IsWindowVisible(hwnd)),
                }
            )
            return True

        user32.EnumWindows(callback, 0)
        return results

    @staticmethod
    def find(title_substring: str, exact: bool = False) -> list[dict[str, Any]]:
        needle = title_substring.casefold()
        found = []
        for window in WindowManager.list_windows():
            title = window["title"].casefold()
            if (title == needle) if exact else (needle in title):
                found.append(window)
        return found

    @staticmethod
    def focus(hwnd: int) -> dict[str, Any]:
        hwnd = int(hwnd)
        if not user32.IsWindow(hwnd):
            raise ValueError(f"Nieprawidłowe okno hwnd={hwnd}")
        user32.ShowWindow(hwnd, SW_RESTORE)
        current_thread = ctypes.windll.kernel32.GetCurrentThreadId()
        foreground = user32.GetForegroundWindow()
        foreground_thread = user32.GetWindowThreadProcessId(foreground, None)
        target_thread = user32.GetWindowThreadProcessId(hwnd, None)
        attached = []
        for thread_id in {foreground_thread, target_thread} - {current_thread}:
            if user32.AttachThreadInput(current_thread, thread_id, True):
                attached.append(thread_id)
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
        finally:
            for thread_id in attached:
                user32.AttachThreadInput(current_thread, thread_id, False)
        return {"hwnd": hwnd, "focused": int(user32.GetForegroundWindow()) == hwnd}

    @staticmethod
    def close(hwnd: int) -> bool:
        return bool(user32.PostMessageW(int(hwnd), WM_CLOSE, 0, 0))

    @staticmethod
    def foreground() -> dict[str, Any]:
        hwnd = int(user32.GetForegroundWindow())
        buffer = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buffer, 512)
        return {"hwnd": hwnd, "title": buffer.value}
