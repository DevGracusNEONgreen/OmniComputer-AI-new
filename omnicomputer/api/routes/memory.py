"""Pamięć zadań agenta."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from ..deps import Services, require_auth

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("")
def recent(limit: int = 20, services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.memory
    return services.memory.recent(limit)


@router.get("/search")
def search(q: str, limit: int = 20, services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.memory
    return services.memory.search(q, limit)


@router.delete("")
def clear(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.memory
    return {"cleared": services.memory.clear()}
