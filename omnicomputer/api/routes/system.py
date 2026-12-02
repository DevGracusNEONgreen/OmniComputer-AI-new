"""Status systemu i diagnostyka."""

from __future__ import annotations

import ctypes
import os
import platform
from typing import Any

from fastapi import APIRouter, Depends

from ..deps import Services, require_auth

router = APIRouter(prefix="/api", tags=["system"])


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


@router.get("/health")
def health(services: Services = Depends(require_auth)) -> dict[str, Any]:
    assert services.permissions and services.audit
    return {
        "status": "ok",
        "version": "0.1.0",
        "binding": f"{services.settings.host}:{services.settings.port}",
        "localhost_only": services.settings.host in {"127.0.0.1", "localhost", "::1"},
        "audit_entries": services.audit._count,
        "emergency_stop": services.permissions.emergency_stop_active,
        "agent_running": services.permissions.agent_running,
        "input_enabled": services.permissions.input_enabled,
    }


@router.get("/status")
def status(services: Services = Depends(require_auth)) -> dict[str, Any]:
    return services.status()


@router.get("/system")
def system_info(services: Services = Depends(require_auth)) -> dict[str, Any]:
    memory = MEMORYSTATUSEX()
    memory.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ram: dict[str, Any] = {}
    if hasattr(ctypes, "windll"):
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
        ram = {
            "total_gb": round(memory.ullTotalPhys / 1024**3, 1),
            "available_gb": round(memory.ullAvailPhys / 1024**3, 1),
            "load_percent": memory.dwMemoryLoad,
        }
    return {
        "os": f"{platform.system()} {platform.release()} {platform.version()}",
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "ram": ram,
        "workspace": str(services.settings.workspace_dir),
        "ocr_backend": __import__("omnicomputer.vision.ocr", fromlist=["available_engines"]).available_engines(),
    }
