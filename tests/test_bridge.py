"""Testy mostu MCP — prawdziwe połączenie Streamable HTTP z lokalnym serwerem."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from bridge.asgi import create_bridge_app
from bridge.config import BridgeSettings
from bridge.tools import TOOL_NAMES
from omnicomputer.api.deps import Services

from .conftest import wait_for


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def bridge_server(services: Services) -> Iterator[dict[str, Any]]:
    settings = BridgeSettings(
        host="127.0.0.1", port=free_port(), token="bridge-test-token", require_token=True,
        approval_timeout_seconds=4,
    )
    app = create_bridge_app(services, settings)
    config = uvicorn.Config(app, host="127.0.0.1", port=settings.port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name="omni-bridge-test")
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "Serwer MCP nie wystartował"
    yield {
        "url": f"http://127.0.0.1:{settings.port}",
        "token": settings.token,
        "settings": settings,
        "services": services,
    }
    server.should_exit = True
    thread.join(timeout=10)


def mcp_call(base_url: str, token: str, tool: str, arguments: dict[str, Any] | None = None):
    async def run():
        async with streamablehttp_client(
            f"{base_url}/mcp", headers={"X-API-Key": token}
        ) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool(tool, arguments or {})

    return asyncio.run(run())


def mcp_tools(base_url: str, token: str):
    async def run():
        async with streamablehttp_client(
            f"{base_url}/mcp", headers={"X-API-Key": token}
        ) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.list_tools()

    return asyncio.run(run())


def auto_approve(services: Services, approved: bool = True) -> threading.Thread:
    """Wątek zatwierdzający zgłoszenia z panelu (symuluje użytkownika)."""
    stop = threading.Event()

    def loop() -> None:
        while not stop.is_set():
            pending = services.permissions.pending_approvals()
            for item in pending:
                try:
                    services.permissions.resolve_approval(item["id"], approved, actor="test-user")
                except (KeyError, ValueError):
                    pass
            time.sleep(0.05)

    thread = threading.Thread(target=loop, daemon=True, name="omni-test-approver")
    thread.start()
    return thread


def text_of(result) -> str:
    return "".join(
        block.text for block in result.content if getattr(block, "type", "") == "text" and hasattr(block, "text")
    )


def test_bridge_requires_token(bridge_server):
    base_url = bridge_server["url"]
    import httpx

    denied = httpx.post(
        f"{base_url}/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Content-Type": "application/json"},
        timeout=5,
        follow_redirects=True,
    )
    assert denied.status_code == 401
    ok = httpx.get(f"{base_url}/health", headers={"X-API-Key": bridge_server["token"]}, timeout=5)
    assert ok.status_code == 200 and ok.json()["status"] == "ok"


def test_mcp_tool_list(bridge_server):
    tools = mcp_tools(bridge_server["url"], bridge_server["token"])
    names = {tool.name for tool in tools.tools}
    assert set(TOOL_NAMES).issubset(names)
    assert len(names) == 11
    for tool in tools.tools:
        assert tool.description and tool.inputSchema is not None


def test_local_connection_status(bridge_server):
    result = mcp_call(bridge_server["url"], bridge_server["token"], "get_computer_status")
    assert result.isError is not True
    data = json.loads(text_of(result))
    assert data["platform"] == "Windows"
    assert "agent_running" in data and "emergency_stop" in data
    assert "notepad" in data["allowed_applications"]


def test_disallowed_key_rejected(bridge_server):
    result = mcp_call(
        bridge_server["url"], bridge_server["token"], "keyboard_press", {"keys": "powershell"}
    )
    assert result.isError is True
    assert "nie jest na liście dozwolonych" in text_of(result)


def test_agent_must_be_started(bridge_server):
    result = mcp_call(
        bridge_server["url"], bridge_server["token"], "mouse_click", {"x": 10, "y": 10}
    )
    assert result.isError is True
    assert "Start Agent" in text_of(result)


def test_create_file_requires_approval_and_is_sandboxed(bridge_server):
    services = bridge_server["services"]
    services.permissions.set_agent_running(True)

    # Ścieżka poza workspace jest odrzucana zanim poprosimy użytkownika o zgodę.
    escaped = mcp_call(
        bridge_server["url"], bridge_server["token"], "create_file",
        {"path": "../escape.txt", "content": "x"},
    )
    assert escaped.isError is True

    approver = auto_approve(services)
    try:
        result = mcp_call(
            bridge_server["url"], bridge_server["token"], "create_file",
            {"path": "mcp/approved.txt", "content": "prawdziwy plik"},
        )
    finally:
        approver.join(timeout=2)
    assert result.isError is not True
    assert (services.settings.workspace_dir / "mcp" / "approved.txt").read_text(encoding="utf-8") == "prawdziwy plik"


def test_read_file_requires_approval(bridge_server):
    services = bridge_server["services"]
    services.permissions.set_agent_running(True)
    target = services.settings.workspace_dir / "mcp" / "secret.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("prywatna treść", encoding="utf-8")

    denied = mcp_call(
        bridge_server["url"], bridge_server["token"], "read_file", {"path": "mcp/secret.txt"}
    )
    assert denied.isError is True  # nikt nie zatwierdził → timeout

    approver = auto_approve(services)
    try:
        result = mcp_call(
            bridge_server["url"], bridge_server["token"], "read_file", {"path": "mcp/secret.txt"}
        )
    finally:
        approver.join(timeout=2)
    assert result.isError is not True
    assert "prywatna treść" in text_of(result)


def test_emergency_stop_via_mcp(bridge_server):
    services = bridge_server["services"]
    services.permissions.set_agent_running(True)
    services.permissions.set_input(True)
    stopped = mcp_call(bridge_server["url"], bridge_server["token"], "emergency_stop")
    assert stopped.isError is not True
    assert services.permissions.emergency_stop_active is True
    assert services.permissions.input_enabled is False

    blocked = mcp_call(
        bridge_server["url"], bridge_server["token"], "mouse_click", {"x": 5, "y": 5}
    )
    assert blocked.isError is True
    assert "Emergency Stop" in text_of(blocked)
