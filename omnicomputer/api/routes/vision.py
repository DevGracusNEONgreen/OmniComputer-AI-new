"""OCR i analiza wizualna ekranu."""

from __future__ import annotations

import base64
import io
from typing import Any

from fastapi import APIRouter, Depends
from PIL import Image
from pydantic import BaseModel

from ...vision.analyzer import VisionAnalyzer
from ..deps import Services, require_auth
from .computer import Region

router = APIRouter(prefix="/api/vision", tags=["vision"])


class TextRequest(BaseModel):
    region: Region | None = None


class DescribeRequest(BaseModel):
    image: str | None = None  # base64; brak => świeży zrzut ekranu


@router.post("/text")
def screen_text(body: TextRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    region = body.region.model_dump() if body.region else None
    return services.computer.screen_text(region=region)


@router.post("/describe")
def describe(body: DescribeRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    if body.image:
        image = Image.open(io.BytesIO(base64.b64decode(body.image))).convert("RGB")
    else:
        image = services.computer.screen.capture()
    return VisionAnalyzer.describe(image)


@router.post("/regions")
def regions(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.computer
    found = VisionAnalyzer.text_regions(services.computer.screen.capture())
    return {"count": len(found), "regions": found}
