"""Integracja MCP z prawdziwym GUI Windows (Notatnik, ekran, klawiatura)."""

from __future__ import annotations

import base64
import time

import pytest

from .conftest import wait_for
from .test_bridge import auto_approve, bridge_server, mcp_call  # noqa: F401
from .test_real_windows import read_clipboard

pytestmark = pytest.mark.real_windows


def text_of(result) -> str:
    return "".join(
        block.text for block in result.content if getattr(block, "type", "") == "text" and hasattr(block, "text")
    )


def test_open_notepad_after_approval(bridge_server):
    services = bridge_server["services"]
    services.permissions.set_agent_running(True)
    approver = auto_approve(services)
    try:
        result = mcp_call(bridge_server["url"], bridge_server["token"], "open_application", {"name": "notepad"})
    finally:
        approver.join(timeout=2)
    assert result.isError is not True, text_of(result)
    import json

    launched = json.loads(text_of(result))
    assert launched["launched"] is True and launched["name"] == "notepad"
    # Bezpośredni odczyt okien przez ten sam serwis (bez dodatkowego klienta HTTP):
    window = wait_for(
        lambda: next(
            (w for w in services.computer.windows(actor="test") if "notatnik" in w["title"].casefold() or "notepad" in w["title"].casefold()),
            None,
        ),
        timeout=15,
    )
    assert window and window["hwnd"]
    services.launcher.terminate(int(launched["pid"]))


def test_get_screen_after_approval(bridge_server):
    services = bridge_server["services"]
    services.permissions.set_agent_running(True)
    approver = auto_approve(services)
    try:
        result = mcp_call(bridge_server["url"], bridge_server["token"], "get_screen")
    finally:
        approver.join(timeout=2)
    assert result.isError is not True, text_of(result)
    images = [b for b in result.content if getattr(b, "type", "") == "image"]
    assert images and images[0].data
    assert len(base64.b64decode(images[0].data)) > 1000


def test_type_text_after_approval(bridge_server):
    services = bridge_server["services"]
    services.permissions.set_agent_running(True)
    services.permissions.set_input(True)
    approver = auto_approve(services)
    before = {int(w["hwnd"]) for w in services.computer.windows(actor="test")}
    try:
        launched_result = mcp_call(
            bridge_server["url"], bridge_server["token"], "open_application", {"name": "notepad"}
        )
        assert launched_result.isError is not True
        import json

        pid = int(json.loads(text_of(launched_result))["pid"])
        time.sleep(1.2)
        window = next(
            (
                w for w in services.computer.windows(actor="test")
                if int(w["hwnd"]) not in before
                and ("notatnik" in w["title"].casefold() or "notepad" in w["title"].casefold())
            ),
            None,
        )
        assert window, "Nie znaleziono okna nowego Notatnika"
        marker = f"MCP-TEST-{int(time.time())}"
        typed = mcp_call(
            bridge_server["url"], bridge_server["token"], "type_text",
            {"text": marker, "hwnd": int(window["hwnd"])},
        )
        assert typed.isError is not True, text_of(typed)
        time.sleep(0.4)
        for keys in ("ctrl+a", "ctrl+c"):
            pressed = mcp_call(
                bridge_server["url"], bridge_server["token"], "keyboard_press", {"keys": keys}
            )
            assert pressed.isError is not True, text_of(pressed)
            time.sleep(0.2)
        assert read_clipboard().strip() == marker
    finally:
        approver.join(timeout=2)
        try:
            services.launcher.terminate(pid)
        except (NameError, UnboundLocalError, RuntimeError):
            pass
