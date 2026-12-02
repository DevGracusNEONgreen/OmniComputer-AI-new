"""Aplikacja ASGI: MCP Streamable HTTP + lokalny panel kontrolny mostu."""

from __future__ import annotations

import contextlib
import hmac
import json
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, FastAPI, HTTPException, Request

if TYPE_CHECKING:
    from omnicomputer.api.deps import Services
from .config import BridgeSettings
from .server import create_mcp_server


def resolve_token(services: Services, settings: BridgeSettings) -> str:
    return settings.token or services.token


class TokenGuard:
    """Wymaga tokenu przy bezpośrednim (lokalnym) dostępie do MCP."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            supplied = headers.get("x-api-key", "")
            if not supplied:
                auth = headers.get("authorization", "")
                if auth.lower().startswith("bearer "):
                    supplied = auth[7:].strip()
            if not supplied or not hmac.compare_digest(supplied, self.token):
                body = json.dumps({"detail": "Nieprawidłowy lub brakujący token Bridge MCP"}).encode("utf-8")
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("ascii")),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def add_bridge_routes(app: FastAPI, services: Services, settings: BridgeSettings, mcp) -> None:
    """Dodaje lokalne endpointy kontrolne (zgody, lista narzędzi, health)."""
    token = resolve_token(services, settings)
    router = APIRouter(tags=["bridge"])

    def authorized(request: Request) -> None:
        supplied = request.headers.get("x-api-key", "")
        if not supplied:
            auth = request.headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                supplied = auth[7:].strip()
        if not supplied or not hmac.compare_digest(supplied, token):
            raise HTTPException(status_code=401, detail="Nieprawidłowy token Bridge")

    @router.get("/health")
    def health(request: Request) -> dict[str, Any]:
        authorized(request)
        assert services.permissions
        return {
            "status": "ok",
            "service": "omniconputer-bridge",
            "mcp_path": settings.mcp_path,
            "require_token": settings.require_token,
            "emergency_stop": services.permissions.emergency_stop_active,
        }

    @router.get("/bridge/tools")
    async def list_tools(request: Request) -> list[str]:
        authorized(request)
        tools = await mcp.list_tools()
        return [tool.name for tool in tools]

    @router.get("/bridge/pending")
    def pending(request: Request) -> list[dict[str, Any]]:
        authorized(request)
        assert services.permissions
        return services.permissions.pending_approvals()

    @router.post("/bridge/approve")
    async def approve(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        authorized(request)
        assert services.permissions
        try:
            result = services.permissions.resolve_approval(
                str(body["id"]), bool(body.get("approved")), actor="bridge-control"
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return result.to_dict()

    @router.post("/bridge/emergency-stop")
    def stop(request: Request) -> dict[str, Any]:
        authorized(request)
        assert services.engine
        return services.engine.emergency_stop(actor="bridge-control", reason="control endpoint")

    app.include_router(router)


def create_bridge_app(
    services: Services, settings: BridgeSettings | None = None
) -> FastAPI:
    """Samodzielny serwer: MCP pod /mcp + panel kontrolny pod /health i /bridge/*."""
    settings = settings or BridgeSettings()
    mcp = create_mcp_server(services, settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Montaż wewnętrznej aplikacji Starlette nie uruchamia jej lifespan —
        # uruchamiamy session manager MCP jawnie.
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="OmniComputer Bridge", version="0.1.0", lifespan=lifespan)
    add_bridge_routes(app, services, settings, mcp)

    mcp_asgi = mcp.streamable_http_app()
    if settings.require_token:
        mcp_asgi = TokenGuard(mcp_asgi, resolve_token(services, settings))
    app.mount(settings.mcp_path, mcp_asgi)
    app.state.mcp = mcp
    return app


def mount_bridge(app: FastAPI, services: Services, settings: BridgeSettings | None = None) -> None:
    """Dołącza most do istniejącego API (wspólne uprawnienia i zgody z UI)."""
    settings = settings or BridgeSettings()
    mcp = create_mcp_server(services, settings)

    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def combined_lifespan(_app: FastAPI):
        async with original_lifespan(_app):
            async with mcp.session_manager.run():
                yield

    app.router.lifespan_context = combined_lifespan
    add_bridge_routes(app, services, settings, mcp)
    mcp_asgi = mcp.streamable_http_app()
    if settings.require_token:
        mcp_asgi = TokenGuard(mcp_asgi, resolve_token(services, settings))
    app.mount(settings.mcp_path, mcp_asgi)
    app.state.mcp = mcp


__all__ = ["TokenGuard", "add_bridge_routes", "create_bridge_app", "mount_bridge", "resolve_token"]
