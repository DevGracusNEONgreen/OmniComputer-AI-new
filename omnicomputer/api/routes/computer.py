"""Ekran, mysz, klawiatura i okna."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..deps import Services, require_auth

router = APIRouter(prefix="/api", tags=["computer"])


class Region(BaseModel):
    left: int
    top: int
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class ScreenshotRequest(BaseModel):
    region: Region | None = None
    scale: float = Field(default=1.0, gt=0.1, le=2.0)
    fmt: str = "JPEG"
    quality: int = Field(default=80, ge=10, le=100)
    save: bool = True
    name: str | None = None
    audit_log: bool = True


class MouseRequest(BaseModel):
    action: str = "move"
    x: int | None = None
    y: int | None = None
    button: str = "left"
    amount: int = 0


class KeyboardRequest(BaseModel):
    action: str = "type"
    text: str = ""
    keys: str | list[str] | None = None


class FocusRequest(BaseModel):
    hwnd: int


class AnalyzeRequest(BaseModel):
    before: str
    after: str
    threshold: int = 18


class LocateRequest(BaseModel):
    template: str
    threshold: float = 0.85
    region: Region | None = None


def _region(region: Region | None) -> dict[str, int] | None:
    return region.model_dump() if region else None


@router.get("/computer/info")
def computer_info(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    return services.computer.screen_info()


@router.get("/computer/windows")
def windows(services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.computer
    return services.computer.windows()


@router.get("/computer/cursor")
def cursor(services: Services = Depends(require_auth)) -> dict[str, int]:
    from ...computer import win32_input

    x, y = win32_input.get_cursor_pos()
    return {"x": x, "y": y}


@router.post("/computer/screenshot")
def screenshot(body: ScreenshotRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    region = _region(body.region)
    try:
        if body.audit_log:
            return services.computer.screenshot(
                region=region, scale=body.scale, fmt=body.fmt, quality=body.quality,
                save=body.save, name=body.name,
            )
        # Podgląd UI: prawdziwy zrzut, ale bez zapisywania każdego odświeżenia w audycie.
        return services.computer.screen.capture_payload(
            region=region, scale=body.scale, fmt=body.fmt, quality=body.quality,
            save=body.save, name=body.name,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/computer/mouse")
def mouse(body: MouseRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    try:
        return services.computer.mouse(body.action, body.x, body.y, body.button, body.amount)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=403 if "wyłączone" in str(exc) or "Emergency" in str(exc) else 400, detail=str(exc)) from exc


@router.post("/computer/keyboard")
def keyboard(body: KeyboardRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    try:
        return services.computer.keyboard(body.action, body.text, body.keys)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=403 if "wyłączone" in str(exc) or "Emergency" in str(exc) else 400, detail=str(exc)) from exc


@router.post("/computer/focus")
def focus(body: FocusRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    try:
        return services.computer.focus(body.hwnd)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/computer/analyze")
def analyze(body: AnalyzeRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    return services.computer.analyze(body.before, body.after, body.threshold)


@router.post("/computer/locate")
def locate(body: LocateRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    return services.computer.locate(
        body.template, body.threshold, region=_region(body.region)
    )
