"""Allowlista aplikacji i ich uruchamianie."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import Services, require_auth
from ...security.permissions import PermissionDenied

router = APIRouter(prefix="/api/apps", tags=["apps"])


class LaunchRequest(BaseModel):
    name: str
    args: list[str] = []


class TerminateRequest(BaseModel):
    pid: int


@router.get("")
def list_apps(services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.launcher
    return services.launcher.list_apps()


@router.post("/launch")
def launch(body: LaunchRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.launcher
    try:
        return services.launcher.launch(body.name, body.args)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (PermissionError, RuntimeError) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/terminate")
def terminate(body: TerminateRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.launcher
    try:
        return services.launcher.terminate(body.pid)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/windows")
def app_windows(services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.computer
    return services.computer.windows()
