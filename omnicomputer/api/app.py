"""Fabryka aplikacji FastAPI + WebSocket + interfejs użytkownika."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import sys
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..config import Settings, get_settings
from ..logging import setup_logging
from ..security.permissions import PermissionDenied
from .deps import Services, create_services
from .events import EventBus
from .routes import router as api_router

UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def create_app(settings: Settings | None = None, services: Services | None = None, start_hotkey: bool = True) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.data_dir, settings.log_level)
    services = services or create_services(settings)
    if settings.host not in {"127.0.0.1", "localhost", "::1"}:
        print("[OmniComputer AI] UWAGA: API nasłuchuje na adresie innym niż localhost!", file=sys.stderr)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        assert services.audit and services.hotkey
        services.audit.record("server.started", result={"binding": f"{settings.host}:{settings.port}"})
        print("=" * 68)
        print("  OmniComputer AI — lokalny agent komputerowy")
        print(f"  API:      http://{settings.host}:{settings.port}")
        print(f"  Token:    {services.token}")
        print(f"  Token zapisany: {settings.data_dir / 'api_token.txt'}")
        print("  Skrót awaryjny: Ctrl+Alt+Shift+O")
        print("=" * 68, flush=True)
        if start_hotkey and sys.platform == "win32":
            services.hotkey.start()
        try:
            yield
        finally:
            services.hotkey.stop()
            if services.browser:
                services.browser.close()
            if services.engine:
                services.engine._pool.shutdown(wait=False, cancel_futures=True)
            services.audit.record("server.stopped")

    app = FastAPI(
        title="OmniComputer AI",
        version="0.1.0",
        description="Lokalny agent komputerowy dla Windows 11 — API tokenizowane, localhost only.",
        lifespan=lifespan,
    )
    app.state.services = services
    app.state.bus = services.bus

    port = settings.port
    origins = [
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
        "http://127.0.0.1",
        "http://localhost",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["X-API-Key", "Authorization", "Content-Type"],
    )

    @app.exception_handler(PermissionDenied)
    async def permission_handler(request: Request, exc: PermissionDenied) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc), "category": exc.category})

    @app.exception_handler(FileNotFoundError)
    async def not_found_handler(request: Request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(FileExistsError)
    async def exists_handler(request: Request, exc: FileExistsError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def value_handler(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(KeyError)
    async def key_handler(request: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc).strip("'")})

    app.include_router(api_router)

    # Most MCP jest domyślnie osadzony w tym samym procesie — zgody z panelu UI
    # i z narzędzi MCP dotyczą wspólnych uprawnień (jedno źródło prawdy).
    if settings.bridge_enabled:
        from bridge.asgi import mount_bridge

        mount_bridge(app, services)

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(UI_DIR / "index.html")

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon() -> FileResponse:
        return FileResponse(UI_DIR / "favicon.svg")

    if UI_DIR.exists():
        app.mount("/ui", StaticFiles(directory=str(UI_DIR)), name="ui")

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket, token: str = Query(default="")) -> None:
        supplied = token or websocket.headers.get("x-api-key", "")
        if not supplied or not hmac.compare_digest(supplied, services.token):
            await websocket.close(code=4401, reason="Invalid API token")
            return
        await websocket.accept()
        bus: EventBus = app.state.bus
        queue = await bus.subscribe()
        await websocket.send_json({"id": "connected", "type": "connected", "data": {"status": "ok"}})

        async def sender() -> None:
            while True:
                event = await queue.get()
                await websocket.send_json(event.to_dict())

        task = asyncio.create_task(sender())
        try:
            while True:
                message = await websocket.receive_text()
                if message == "ping":
                    await websocket.send_json({"id": "pong", "type": "pong", "data": {}})
        except WebSocketDisconnect:
            pass
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            await bus.unsubscribe(queue)

    return app


app = create_app()
