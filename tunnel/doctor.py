"""Diagnostyka lokalnego Mostu i gotowości do tunelu.

Nie testuje połączenia z ChatGPT — do tego potrzebne są prawdziwe
poświadczenia i konfigurator konektora po stronie OpenAI.
"""

from __future__ import annotations

import shutil
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import TunnelProfile


def check_local_bridge(mcp_url: str, token: str = "", timeout: float = 3.0) -> dict[str, Any]:
    """Sprawdza, czy lokalny serwer MCP odpowiada na swoim endpoincie zdrowia."""
    parsed = urlparse(mcp_url)
    health_url = f"{parsed.scheme}://{parsed.netloc}/health"
    try:
        response = httpx.get(health_url, headers={"X-API-Key": token} if token else {}, timeout=timeout)
        return {
            "ok": response.status_code == 200,
            "url": health_url,
            "status_code": response.status_code,
            "detail": "Lokalny Bridge odpowiada." if response.status_code == 200 else response.text[:200],
        }
    except httpx.HTTPError as exc:
        return {"ok": False, "url": health_url, "status_code": None, "detail": str(exc)}


def find_tunnel_client() -> dict[str, Any]:
    path = shutil.which("tunnel-client")
    return {"ok": bool(path), "path": path, "detail": path or "tunnel-client nie jest w PATH"}


def run_checks(profile: TunnelProfile, token: str = "") -> dict[str, Any]:
    """Zwraca wyniki testów lokalnych i wyraźnie oznacza część zdalną jako nieprzetestowaną."""
    checks = {
        "profile_valid": {"ok": True, "detail": "Profil poprawny"},
        "tunnel_client": find_tunnel_client(),
        "local_bridge": check_local_bridge(profile.mcp_url, token),
    }
    try:
        profile.validate()
    except ValueError as exc:
        checks["profile_valid"] = {"ok": False, "detail": str(exc)}

    all_local_ok = all(v["ok"] for v in checks.values())
    return {
        "checks": checks,
        "local_ready": all_local_ok,
        "chatgpt_connection": {
            "tested": False,
            "status": "untested",
            "detail": "Wymagane są poświadczenia OpenAI i konektor ChatGPT. Uruchom `tunnel-client doctor --profile-file ...` i wykonaj testowe wywołanie narzędzia w ChatGPT.",
        },
        "profile_yaml": profile.to_yaml() if checks["profile_valid"]["ok"] else None,
        "next_commands": profile.commands() if checks["profile_valid"]["ok"] else [],
    }
