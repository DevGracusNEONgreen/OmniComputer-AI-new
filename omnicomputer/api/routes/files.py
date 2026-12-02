"""Operacje na plikach w sandboxie workspace."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import Services, require_auth
from ...security.permissions import PermissionDenied

router = APIRouter(prefix="/api/files", tags=["files"])


class WriteRequest(BaseModel):
    path: str
    content: str
    overwrite: bool = False
    confirm: bool = False


class AppendRequest(BaseModel):
    path: str
    content: str


class MkdirRequest(BaseModel):
    path: str


@router.get("")
def list_files(path: str = ".", services: Services = Depends(require_auth)) -> list[dict[str, Any]]:
    assert services.files
    try:
        return services.files.list(path)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/read")
def read_file(path: str, max_bytes: int = 200_000, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.files
    try:
        return services.files.read(path, max_bytes)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/write")
def write_file(body: WriteRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.files
    try:
        return services.files.write(body.path, body.content, body.overwrite, body.confirm)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/append")
def append_file(body: AppendRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.files
    try:
        return services.files.append(body.path, body.content)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/mkdir")
def mkdir(body: MkdirRequest, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.files
    try:
        return services.files.mkdir(body.path)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("")
def delete_file(path: str, confirm: bool = False, services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.files
    try:
        return services.files.delete(path, confirm)
    except PermissionDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
