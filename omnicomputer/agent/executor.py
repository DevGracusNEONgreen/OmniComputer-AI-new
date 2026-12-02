"""Silnik wykonawczy: bezpiecznie wykonuje plany krok po kroku."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..apps import AppLauncher
from ..browser import BrowserController
from ..computer import ComputerController
from ..config import Settings
from ..files import FileManager
from ..logging import get_logger
from ..security.audit import AuditLog
from ..security.permissions import PermissionDenied, PermissionManager
from .models import Action, StepResult, Task, TaskStatus
from .planner import Planner

log = get_logger("agent.executor")

WINDOW_SYNONYMS = {
    "notepad": ("notatnik", "notepad"),
    "calculator": ("kalkulator", "calculator"),
    "explorer": ("eksplorator", "explorer"),
}


class TaskEngine:
    def __init__(
        self,
        settings: Settings,
        permissions: PermissionManager,
        audit: AuditLog,
        publish,
        computer: ComputerController,
        launcher: AppLauncher,
        files: FileManager,
        browser: BrowserController,
        max_workers: int = 2,
        memory=None,
    ):
        self.memory = memory
        self.settings = settings
        self.permissions = permissions
        self.audit = audit
        self.publish = publish
        self.computer = computer
        self.launcher = launcher
        self.files = files
        self.browser = browser
        self.planner = Planner(settings)
        self._tasks: dict[str, Task] = {}
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="omni-agent")

    # ---------- API zadań ----------
    def submit(self, goal: str, actor: str = "local", auto_approve: bool = False) -> Task:
        if not goal.strip():
            raise ValueError("Polecenie nie może być puste")
        if self.permissions.emergency_stop_active:
            raise PermissionDenied("Emergency Stop jest aktywny — wznow agenta", "unknown")
        if not self.permissions.agent_running:
            raise PermissionDenied("Agent nie jest uruchomiony — naciśnij Start Agent", "unknown")

        plan = self.planner.plan(goal)
        if not plan.steps:
            plan.steps = [Action(type="report", description="Brak kroków", params={"message": "Plan jest pusty."})]

        task = Task(goal=goal, plan=plan, actor=actor)
        with self._lock:
            self._tasks[task.id] = task
        self.audit.record(
            "agent.task.submitted",
            params={"task_id": task.id, "goal": goal, "source": plan.source},
            result={"steps": len(plan.steps)},
            actor=actor,
        )
        self.publish("task_created", task.to_dict())
        self._pool.submit(self._run, task, auto_approve)
        return task

    def get_task(self, task_id: str) -> Task:
        with self._lock:
            task = self._tasks.get(task_id)
        if not task:
            raise KeyError(f"Nie znaleziono zadania {task_id}")
        return task

    def list_tasks(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            tasks = sorted(self._tasks.values(), key=lambda t: t.created_at, reverse=True)[:limit]
        return [t.to_dict() for t in tasks]

    def active_tasks(self) -> list[dict[str, Any]]:
        active = {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.AWAITING_APPROVAL}
        with self._lock:
            return [t.to_dict() for t in self._tasks.values() if t.status in active]

    def emergency_stop(self, actor: str = "local", reason: str = "user request") -> dict[str, Any]:
        self.permissions.emergency_stop(actor=actor, reason=reason)
        try:
            self.computer.release_modifiers()
        except Exception:
            log.exception("Nie udało się zwolnić klawiszy przy Emergency Stop")
        with self._lock:
            for task in self._tasks.values():
                if task.status in {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.AWAITING_APPROVAL}:
                    task.status = TaskStatus.STOPPED
                    task.error = "Emergency Stop"
                    task.updated_at = time.time()
                    self.publish("task_updated", task.to_dict())
        self.publish("agent_stopped", {"actor": actor, "reason": reason})
        return self.permissions.status()

    def resume(self, actor: str = "local") -> dict[str, Any]:
        status = self.permissions.resume(actor=actor)
        self.publish("agent_resumed", status)
        return status

    def cancel(self, task_id: str, actor: str = "local") -> Task:
        task = self.get_task(task_id)
        with self._lock:
            if task.status in {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.AWAITING_APPROVAL}:
                task.status = TaskStatus.CANCELLED
                task.error = "Anulowano przez użytkownika"
                task.updated_at = time.time()
        self.audit.record("agent.task.cancelled", params={"task_id": task_id}, actor=actor)
        self.publish("task_updated", task.to_dict())
        return task

    # ---------- wykonanie ----------
    def _run(self, task: Task, auto_approve: bool) -> None:
        with self._lock:
            task.status = TaskStatus.RUNNING
            task.updated_at = time.time()
        self.publish("task_started", task.to_dict())
        log.info("Start zadania %s: %s", task.id, task.goal)

        for index, action in enumerate(task.plan.steps):
            if self.permissions.emergency_stop_active:
                self._finish(task, TaskStatus.STOPPED, "Emergency Stop w trakcie zadania")
                return
            with self._lock:
                if task.status == TaskStatus.CANCELLED:
                    return
                task.current_step = index + 1
                task.updated_at = time.time()
            self.publish("step_started", {"task_id": task.id, "index": index, "action": action.to_dict()})

            if action.requires_approval and not auto_approve:
                request = self.permissions.request_approval(
                    action.type,
                    action.description or f"Zatwierdź akcję {action.type}",
                    action.params,
                    actor=task.actor,
                )
                with self._lock:
                    task.status = TaskStatus.AWAITING_APPROVAL
                self.publish("task_updated", task.to_dict())
                approved = self.permissions.wait_for_approval(request)
                with self._lock:
                    task.status = TaskStatus.RUNNING
                if not approved:
                    self._finish(task, TaskStatus.FAILED, f"Odrzucono zatwierdzenie dla {action.type}")
                    return

            try:
                result = self._dispatch(action, task)
                with self._lock:
                    task.results.append(StepResult(index=index, action=action.type, status="ok", result=result))
                self.audit.record(
                    "agent.step",
                    params={"task_id": task.id, "index": index, "action": action.type},
                    result=result,
                    actor=task.actor,
                )
                self.publish(
                    "step_completed",
                    {"task_id": task.id, "index": index, "action": action.type, "result": result},
                )
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                with self._lock:
                    task.results.append(StepResult(index=index, action=action.type, status="error", error=error))
                self.audit.record(
                    "agent.step",
                    params={"task_id": task.id, "index": index, "action": action.type},
                    status="error", error=error, actor=task.actor,
                )
                self.publish("step_failed", {"task_id": task.id, "index": index, "action": action.type, "error": error})
                self._finish(task, TaskStatus.FAILED, error)
                return

        self._finish(task, TaskStatus.COMPLETED, None)

    def _finish(self, task: Task, status: TaskStatus, error: str | None) -> None:
        with self._lock:
            task.status = status
            task.error = error
            task.updated_at = time.time()
        self.audit.record(
            "agent.task.finished",
            params={"task_id": task.id, "status": status.value},
            result={"steps": len(task.results), "error": error},
            status="ok" if status == TaskStatus.COMPLETED else "failed",
            actor=task.actor,
        )
        snapshot = task.to_dict()
        self.publish("task_completed" if status == TaskStatus.COMPLETED else "task_finished", snapshot)
        if self.memory:
            try:
                self.memory.remember(snapshot)
            except Exception:
                log.exception("Nie udało się zapisać zadania w pamięci")
        log.info("Zadanie %s zakończone: %s", task.id, status.value)

    # ---------- dyspozycja akcji ----------
    def _dispatch(self, action: Action, task: Task) -> Any:
        p = action.params
        kind = action.type
        actor = task.actor

        if kind == "screenshot":
            return self.computer.screenshot(
                region=p.get("region"), scale=float(p.get("scale", 1.0)),
                fmt=p.get("fmt", "JPEG"), quality=int(p.get("quality", 80)),
                save=bool(p.get("save", True)), name=p.get("name"), actor=actor,
            )
        if kind == "screen_text":
            return self.computer.screen_text(region=p.get("region"), actor=actor)
        if kind == "screen_info":
            return self.computer.screen_info(actor=actor)
        if kind == "windows":
            return self.computer.windows(actor=actor)
        if kind == "analyze":
            return self.computer.analyze(p["before"], p["after"], int(p.get("threshold", 18)), actor=actor)
        if kind == "locate":
            return self.computer.locate(p["template"], float(p.get("threshold", 0.85)), actor=actor, region=p.get("region"))
        if kind == "mouse":
            return self.computer.mouse(
                p.get("action", "move"), p.get("x"), p.get("y"),
                p.get("button", "left"), int(p.get("amount", 0)), actor=actor,
            )
        if kind == "click":
            return self.computer.mouse("click", p.get("x"), p.get("y"), p.get("button", "left"), actor=actor)
        if kind == "keyboard":
            return self.computer.keyboard(p.get("action", "type"), p.get("text", ""), p.get("keys"), actor=actor)
        if kind == "type":
            target = str(p.get("target", "")).casefold()
            if target:
                hwnd = self._find_window({"title": target})
                self.computer.focus(hwnd, actor=actor)
                time.sleep(0.3)
            return self.computer.keyboard("type", str(p.get("text", "")), actor=actor)
        if kind == "press":
            return self.computer.keyboard("press", keys=p.get("keys", p.get("key")), actor=actor)
        if kind == "launch_app":
            result = self.launcher.launch(str(p.get("name", "")), p.get("args", []), actor=actor)
            time.sleep(0.6)
            return result
        if kind == "focus_window":
            hwnd = self._find_window(p)
            return self.computer.focus(hwnd, actor=actor)
        if kind == "close_window":
            hwnd = self._find_window(p)
            return self.computer.close_window(hwnd, actor=actor)
        if kind == "file_write":
            return self.files.write(
                str(p.get("path", "")), str(p.get("content", "")),
                overwrite=bool(p.get("overwrite", False)),
                confirm=bool(p.get("confirm", False)), actor=actor,
            )
        if kind == "file_read":
            return self.files.read(str(p.get("path", "")), int(p.get("max_bytes", 200_000)))
        if kind == "file_list":
            return self.files.list(str(p.get("path", ".")))
        if kind == "open_url":
            return self.browser.open_url(str(p.get("url", "")), actor=actor)
        if kind == "browser_click":
            return self.browser.click(str(p.get("selector", "")), actor=actor)
        if kind == "browser_fill":
            return self.browser.fill(str(p.get("selector", "")), str(p.get("value", "")), actor=actor)
        if kind == "wait":
            seconds = min(max(float(p.get("seconds", 1)), 0), 30)
            time.sleep(seconds)
            return {"waited_seconds": seconds}
        if kind == "report":
            return {"message": p.get("message", ""), "reported": True}
        if kind == "emergency_stop":
            return self.emergency_stop(actor=actor, reason="agent action")
        raise ValueError(f"Nieobsługiwana akcja agenta: {kind}")

    def _find_window(self, params: dict[str, Any]) -> int:
        if params.get("hwnd") is not None:
            return int(params["hwnd"])
        needle = str(params.get("title", params.get("class", ""))).casefold()
        if not needle:
            raise ValueError("Podaj hwnd albo title okna")
        synonyms = WINDOW_SYNONYMS.get(needle, (needle,))
        for window in self.computer.windows(actor="agent"):
            haystack = f"{window['title']} {window['class']}".casefold()
            if any(word in haystack for word in synonyms):
                return int(window["hwnd"])
        raise ValueError(f"Nie znaleziono okna pasującego do '{needle}'")
