"""Podgląd logów diagnostycznych."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from ..deps import Services, require_auth

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("")
def logs(limit: int = Query(default=100, ge=1, le=1000), services: Services = Depends(require_auth)) -> dict[str, Any]:
    path = services.settings.log_path
    lines: list[str] = []
    if path.exists():
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()[-limit:]
    return {"count": len(lines), "lines": [line.rstrip() for line in lines], "path": str(path)}
