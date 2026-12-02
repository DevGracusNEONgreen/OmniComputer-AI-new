"""Testy planner'a i silnika zadań."""

from __future__ import annotations

import json
import time

from omnicomputer.agent import Planner
from omnicomputer.agent.models import Action, Plan, TaskStatus

from .conftest import wait_for


def test_local_planner_rules(settings):
    planner = Planner(settings)
    assert planner.plan("uruchom notatnik").steps[0].params["name"] == "notepad"
    assert planner.plan("otwórz kalkulator").steps[0].params["name"] == "calculator"
    assert planner.plan("zrób screenshot").steps[0].type == "screenshot"
    assert "screenshot" in [s.type for s in planner.plan("przeczytaj ekran").steps]
    typed = planner.plan("wpisz 'test123' do notatnika").steps
    assert any(s.type == "type" and s.params.get("text") == "test123" for s in typed)
    written = planner.plan("zapisz plik test.txt o treści 'hello'").steps
    assert written[0].type == "file_write" and written[0].params["path"] == "test.txt"
    assert planner.plan("nie wiem co robić").steps[0].type == "report"


def test_planner_accepts_user_json_plan(settings):
    plan = Planner(settings).plan(json.dumps({"steps": [{"type": "report", "params": {"message": "ok"}}]}))
    assert plan.source == "user-json" and plan.steps[0].type == "report"


def test_task_completes_real_steps(client):
    client.post("/api/agent/start")
    plan = {
        "steps": [
            {"type": "file_write", "params": {"path": "agent/raport.txt", "content": "wykonane"}},
            {"type": "wait", "params": {"seconds": 0.1}},
        ]
    }
    task = client.post("/api/agent/tasks", json={"goal": json.dumps(plan)}).json()
    final = wait_for(lambda: _done(client, task["id"]), timeout=15)
    assert final["status"] == TaskStatus.COMPLETED.value
    assert all(r["status"] == "ok" for r in final["results"])
    assert client.get("/api/files/read?path=agent/raport.txt").json()["content"] == "wykonane"


def _done(client, task_id):
    task = client.get(f"/api/agent/tasks/{task_id}").json()
    return task if task["status"] in {"completed", "failed", "stopped", "cancelled"} else None


def test_approval_gate(client, services):
    client.post("/api/agent/start")
    plan = {
        "steps": [
            {
                "type": "file_write",
                "params": {"path": "agent/zatwierdzone.txt", "content": "po zgodzie"},
                "description": "Zapisz plik po zatwierdzeniu",
                "requires_approval": True,
            }
        ]
    }
    task = client.post("/api/agent/tasks", json={"goal": json.dumps(plan)}).json()
    waiting = wait_for(
        lambda: client.get(f"/api/agent/tasks/{task['id']}").json()
        if client.get(f"/api/agent/tasks/{task['id']}").json()["status"] == "awaiting_approval"
        else None,
        timeout=10,
    )
    assert waiting["status"] == "awaiting_approval"
    approvals = client.get("/api/security/approvals").json()
    assert len(approvals) == 1

    rejected = client.post(f"/api/security/approvals/{approvals[0]['id']}", json={"approved": False})
    assert rejected.status_code == 200
    final = wait_for(lambda: _done(client, task["id"]), timeout=10)
    assert final["status"] == "failed"
    assert not (services.settings.workspace_dir / "agent" / "zatwierdzone.txt").exists()


def test_emergency_stop_interrupts_multistep_task(client):
    client.post("/api/agent/start")
    plan = {"steps": [{"type": "wait", "params": {"seconds": 5}}, {"type": "screenshot"}]}
    task = client.post("/api/agent/tasks", json={"goal": json.dumps(plan)}).json()
    wait_for(lambda: client.get(f"/api/agent/tasks/{task['id']}").json()["status"] == "running", timeout=5)
    stopped = client.post("/api/agent/emergency-stop").json()
    assert stopped["emergency_stop"] is True
    final = wait_for(lambda: _done(client, task["id"]), timeout=5)
    assert final["status"] == "stopped"
    assert client.post("/api/agent/tasks", json={"goal": "zrób screenshot"}).status_code == 400


def test_chat_reports_stopped_state(client):
    reply = client.post("/api/agent/chat", json={"message": "uruchom notatnik"}).json()
    assert "Start Agent" in reply["reply"]
    stopped = client.post("/api/agent/chat", json={"message": "emergency stop"}).json()
    assert "Emergency Stop" in stopped["reply"]


def test_models_roundtrip():
    task = Plan(goal="x", steps=[Action(type="report")])
    assert task.steps[0].type == "report"
