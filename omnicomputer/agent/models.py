"""Modele danych planów i zadań agenta."""

from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"
    CANCELLED = "cancelled"


class Action(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    params: dict[str, Any] = Field(default_factory=dict)
    description: str = ""
    requires_approval: bool = False

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


class Plan(BaseModel):
    goal: str
    steps: list[Action] = Field(default_factory=list)
    rationale: str = ""
    source: str = "local"

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


class StepResult(BaseModel):
    index: int
    action: str
    status: str
    result: Any = None
    error: str | None = None
    finished_at: float = Field(default_factory=time.time)


class Task(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    goal: str
    plan: Plan
    status: TaskStatus = TaskStatus.PENDING
    current_step: int = 0
    results: list[StepResult] = Field(default_factory=list)
    error: str | None = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    actor: str = "local"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal": self.goal,
            "status": self.status.value,
            "current_step": self.current_step,
            "total_steps": len(self.plan.steps),
            "plan": self.plan.to_dict(),
            "results": [r.model_dump() for r in self.results],
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "actor": self.actor,
        }
