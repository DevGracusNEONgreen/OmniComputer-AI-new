"""Testy polityk bezpieczeństwa — bez dotykania realnego GUI."""

from __future__ import annotations

import json

import pytest

from omnicomputer.security.audit import AuditLog
from omnicomputer.security.permissions import PermissionDenied

from .conftest import wait_for


def test_requires_token(client):
    assert client.get("/api/health", headers={"X-API-Key": ""}).status_code == 401
    assert client.get("/api/health", headers={"X-API-Key": "wrong-token"}).json()["detail"].startswith("Nieprawidłowy")


def test_health_is_localhost_only(client):
    data = client.get("/api/health").json()
    assert data["status"] == "ok"
    assert data["localhost_only"] is True
    assert data["input_enabled"] is False
    assert data["emergency_stop"] is False


def test_input_disabled_blocks_mouse(client):
    client.post("/api/agent/start")
    response = client.post("/api/computer/mouse", json={"action": "move", "x": 10, "y": 10})
    assert response.status_code == 403
    assert "wyłączone" in response.json()["detail"].lower()

    client.post("/api/security/input", json={"enabled": True})
    assert client.post("/api/computer/mouse", json={"action": "move", "x": 10, "y": 10}).status_code == 200


def test_app_allowlist(client):
    client.post("/api/agent/start")
    assert client.post("/api/apps/launch", json={"name": "powershell"}).status_code == 403
    assert client.post("/api/apps/launch", json={"name": "cmd"}).status_code == 403
    apps = client.get("/api/apps").json()
    assert {"notepad", "calculator"}.issubset({a["name"] for a in apps})


def test_file_sandbox_blocks_traversal(client, tmp_path):
    client.post("/api/agent/start")
    response = client.post(
        "/api/files/write",
        json={"path": "../outside.txt", "content": "tajne"},
    )
    assert response.status_code == 403
    assert not (tmp_path / "outside.txt").exists()


def test_destructive_requires_confirmation(client):
    client.post("/api/agent/start")
    client.post("/api/files/write", json={"path": "do_usuniecia.txt", "content": "x"})
    assert client.delete("/api/files?path=do_usuniecia.txt").status_code == 403
    assert client.delete("/api/files?path=do_usuniecia.txt&confirm=true").status_code == 200
    assert client.get("/api/files/read?path=do_usuniecia.txt").status_code == 400


def test_emergency_stop_blocks_everything(client):
    client.post("/api/agent/start")
    client.post("/api/security/input", json={"enabled": True})
    stopped = client.post("/api/agent/emergency-stop").json()
    assert stopped["emergency_stop"] is True
    assert stopped["input_enabled"] is False
    assert stopped["agent_running"] is False
    assert client.post("/api/computer/mouse", json={"action": "move", "x": 5, "y": 5}).status_code == 403
    assert client.post("/api/agent/tasks", json={"goal": "zrób screenshot"}).status_code == 400

    resumed = client.post("/api/agent/resume").json()
    assert resumed["emergency_stop"] is False
    assert resumed["input_enabled"] is False  # nadal wymaga osobnej aktywacji


def test_audit_hash_chain_detects_tampering(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    log.record("test.action", params={"value": 1})
    log.record("test.action2")
    valid, count = log.verify_integrity()
    assert valid and count == 2

    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[0])
    entry["result"] = {"value": "zmienione"}
    lines[0] = json.dumps(entry)
    (tmp_path / "audit.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    valid_after, _ = AuditLog(tmp_path / "audit.jsonl").verify_integrity()
    assert valid_after is False


def test_permission_denied_carries_category():
    with pytest.raises(PermissionDenied) as exc:
        raise PermissionDenied("test", "input")
    assert exc.value.category == "input"
