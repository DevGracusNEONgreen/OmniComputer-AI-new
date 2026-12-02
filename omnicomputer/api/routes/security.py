"""Uprawnienia, zatwierdzania i dziennik audytu."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..deps import Services, require_auth

router = APIRouter(prefix="/api/security", tags=["security"])


class ToggleRequest(BaseModel):
    enabled: bool


class ApprovalRequest(BaseModel):
    approved: bool
    actor: str = "local"


@router.get("/permissions")
def permissions(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.permissions
    return services.permissions.status()


@router.post("/input")
def set_input(body: ToggleRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.permissions and services.computer
    status = services.permissions.set_input(body.enabled, actor="local")
    if not body.enabled:
        services.computer.release_modifiers()
    return status


@router.post("/browser")
def set_browser(body: ToggleRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.permissions
    return services.permissions.set_browser(body.enabled, actor="local")


@router.get("/approvals")
def approvals(services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.permissions
    return services.permissions.pending_approvals()


@router.post("/approvals/{approval_id}")
def resolve_approval(
    approval_id: str, body: ApprovalRequest, services: Services = Depends(require_auth)
) -> dict[str, Any]:
    assert services.permissions
    try:
        request = services.permissions.resolve_approval(approval_id, body.approved, actor=body.actor)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return request.to_dict()


@router.get("/audit")
def audit_log(limit: int = Query(default=100, ge=1, le=2000), services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.audit
    return services.audit.recent(limit)


@router.get("/audit/verify")
def verify_audit(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.audit
    valid, count = services.audit.verify_integrity()
    return {"valid": valid, "entries": count}


@router.get("/hotkey")
def hotkey_status(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.hotkey
    return services.hotkey.status()
