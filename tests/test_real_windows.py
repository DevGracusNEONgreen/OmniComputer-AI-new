"""Prawdziwe testy GUI na interaktywnej sesji Windows 11.

Nie używają mocków: uruchamiają Notatnik i Kalkulator, wysyłają zdarzenia
SendInput, czytają schowek systemowy i zapisują pliki na dysku.
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from pathlib import Path

import pytest

from .conftest import wait_for

pytestmark = pytest.mark.real_windows

CF_UNICODETEXT = 13


def read_clipboard() -> str:
    """Odczytuje prawdziwy schowek Windows (CF_UNICODETEXT)."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]

    if not user32.OpenClipboard(None):
        raise OSError(ctypes.get_last_error(), "OpenClipboard nie powiodło się")
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            raise OSError(ctypes.get_last_error(), "Brak tekstu w schowku")
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            raise OSError(ctypes.get_last_error(), "GlobalLock nie powiodło się")
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(pointer)
    finally:
        user32.CloseClipboard()


def find_window(client, *needles: str) -> dict | None:
    for window in client.get("/api/computer/windows").json():
        title = window["title"].casefold()
        if any(n in title for n in needles):
            return window
    return None


def find_new_window(client, before: set[int], *needles: str) -> dict | None:
    """Notepad.exe na Win11 to stub UWP — nowe okno ma inny PID, więc porównujemy hwnd."""
    for window in client.get("/api/computer/windows").json():
        title = window["title"].casefold()
        if int(window["hwnd"]) not in before and any(n in title for n in needles):
            return window
    return None


@pytest.mark.skipif(not hasattr(ctypes, "windll"), reason="Wymagany Windows")
def test_launch_notepad_and_type_approved_text(client, services):
    client.post("/api/agent/start")
    before = {int(w["hwnd"]) for w in client.get("/api/computer/windows").json()}
    launched = client.post("/api/apps/launch", json={"name": "notepad"}).json()
    assert launched["launched"] is True
    try:
        window = wait_for(lambda: find_new_window(client, before, "notatnik", "notepad"), timeout=15)
        assert window and window["hwnd"]
        assert client.post("/api/computer/focus", json={"hwnd": window["hwnd"]}).json()["focused"] is True

        client.post("/api/security/input", json={"enabled": True})
        marker = f"OMNI-TEST-{int(time.time())}"
        typed = client.post("/api/computer/keyboard", json={"action": "type", "text": marker})
        assert typed.status_code == 200 and typed.json()["chars"] == len(marker)
        time.sleep(0.4)
        client.post("/api/computer/keyboard", json={"action": "press", "keys": "ctrl+a"})
        time.sleep(0.2)
        client.post("/api/computer/keyboard", json={"action": "press", "keys": "ctrl+c"})
        time.sleep(0.4)
        assert read_clipboard().strip() == marker
    finally:
        client.post("/api/agent/emergency-stop")
        if launched.get("pid"):
            services.launcher.terminate(int(launched["pid"]))


@pytest.mark.skipif(not hasattr(ctypes, "windll"), reason="Wymagany Windows")
def test_launch_calculator(client, services):
    client.post("/api/agent/start")
    launched = client.post("/api/apps/launch", json={"name": "calculator"}).json()
    assert launched["launched"] is True
    try:
        window = wait_for(lambda: find_window(client, "kalkulator", "calculator"), timeout=15)
        assert window and window["title"]
    finally:
        if launched.get("pid"):
            services.launcher.terminate(int(launched["pid"]))


@pytest.mark.skipif(not hasattr(ctypes, "windll"), reason="Wymagany Windows")
def test_screenshot_saved_on_disk(client, services):
    result = client.post("/api/computer/screenshot", json={"scale": 0.3, "name": "real_windows_test"}).json()
    path = Path(result["path"])
    assert path.exists() and path.stat().st_size > 1000


@pytest.mark.skipif(not hasattr(ctypes, "windll"), reason="Wymagany Windows")
def test_save_test_file_in_project(client, services):
    client.post("/api/agent/start")
    result = client.post(
        "/api/files/write", json={"path": "test_results/real_windows.txt", "content": "OmniComputer AI — prawdziwy test"}
    )
    assert result.status_code == 200
    path = services.settings.workspace_dir / "test_results" / "real_windows.txt"
    assert path.exists()
    assert path.read_text(encoding="utf-8") == "OmniComputer AI — prawdziwy test"


@pytest.mark.skipif(not hasattr(ctypes, "windll"), reason="Wymagany Windows")
def test_emergency_stop_blocks_input(client):
    client.post("/api/agent/start")
    client.post("/api/security/input", json={"enabled": True})
    client.post("/api/agent/emergency-stop")
    response = client.post("/api/computer/keyboard", json={"action": "type", "text": "nie powinno być wpisane"})
    assert response.status_code == 403
    assert client.get("/api/health").json()["emergency_stop"] is True
