"""Chat, zadania i kontrola agenta."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..deps import Services, require_auth

router = APIRouter(prefix="/api/agent", tags=["agent"])


class TaskRequest(BaseModel):
    goal: str
    auto_approve: bool = False


class ChatRequest(BaseModel):
    message: str
    auto_approve: bool = False


@router.post("/start")
def start_agent(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.permissions
    return services.permissions.set_agent_running(True, actor="local")


@router.post("/stop")
def stop_agent(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.engine
    return services.engine.emergency_stop(actor="local", reason="Stop Agent button")


@router.post("/resume")
def resume_agent(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.engine
    return services.engine.resume(actor="local")


@router.post("/emergency-stop")
def emergency_stop(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.engine
    return services.engine.emergency_stop(actor="local", reason="Emergency Stop button")


@router.post("/tasks", status_code=202)
def submit_task(body: TaskRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.engine
    try:
        task = services.engine.submit(body.goal, auto_approve=body.auto_approve)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return task.to_dict()


@router.get("/tasks")
def list_tasks(limit: int = Query(default=50, ge=1, le=500), services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.engine
    return services.engine.list_tasks(limit)


@router.get("/tasks/{task_id}")
def get_task(task_id: str, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.engine
    try:
        return services.engine.get_task(task_id).to_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.engine
    try:
        return services.engine.cancel(task_id).to_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/chat")
def chat(body: ChatRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    """Chat powiązany z prawdziwym silnikiem zadań."""
    assert services.engine and services.permissions
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Pusta wiadomość")

    if re.search(r"\b(emergency stop|stop awaryjny|zatrzymaj się|zatrzymaj agenta)\b", message, re.IGNORECASE):
        services.engine.emergency_stop(actor="local", reason="chat")
        return {"reply": "🛑 Emergency Stop — agent zatrzymany. Wszystkie akcje zablokowane.", "task": None}
    if re.search(r"\b(wznów|resume|kontynuuj)\b", message, re.IGNORECASE):
        services.engine.resume(actor="local")
        return {"reply": "Agent wznowiony. Pamiętaj: mysz i klawiatura nadal wymagają aktywacji.", "task": None}

    if services.permissions.emergency_stop_active:
        return {"reply": "Emergency Stop jest aktywny. Napisz 'wznów', aby odblokować agenta.", "task": None}
    if not services.permissions.agent_running:
        return {"reply": "Agent jest zatrzymany — naciśnij przycisk ▶ Start Agent, aby go uruchomić.", "task": None}

    task = services.engine.submit(message, auto_approve=body.auto_approve)
    step_count = len(task.plan.steps)
    pending = [s.id for s in (services.permissions.pending_approvals())]
    reply = f"Przyjąto zadanie ({step_count} kroków, plan: {task.plan.source})."
    if pending:
        reply += " Oczekuję na zatwierdzenie w panelu Uprawnienia."
    return {"reply": reply, "task": task.to_dict()}
