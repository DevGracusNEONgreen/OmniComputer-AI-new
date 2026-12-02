"""Kontrola przeglądarki (opcjonalna)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..deps import Services, require_auth
from pydantic import BaseModel

router = APIRouter(prefix="/api/browser", tags=["browser"])


class UrlRequest(BaseModel):
    url: str


class SelectorRequest(BaseModel):
    selector: str


class FillRequest(BaseModel):
    selector: str
    value: str


@router.get("/status")
def browser_status(services: Services = Depends(require_auth)) -> dict[str, object]:
    assert services.browser
    return services.browser.status()


@router.post("/open")
def open_url(body: UrlRequest, services: Services = Depends(require_auth)) -> dict[str, object]:
    assert services.browser
    return services.browser.open_url(body.url)


@router.post("/text")
def get_text(body: SelectorRequest, services: Services = Depends(require_auth)) -> dict[str, object]:
    assert services.browser
    return services.browser.get_text(body.selector)


@router.post("/click")
def click(body: SelectorRequest, services: Services = Depends(require_auth)) -> dict[str, object]:
    assert services.browser
    return services.browser.click(body.selector)


@router.post("/fill")
def fill(body: FillRequest, services: Services = Depends(require_auth)) -> dict[str, object]:
    assert services.browser
    return services.browser.fill(body.selector, body.value)
