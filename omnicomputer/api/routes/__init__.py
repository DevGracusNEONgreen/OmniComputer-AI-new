"""Zbiór routerów API."""

from fastapi import APIRouter

from . import agent, apps, browser, computer, files, logs, memory, security, system, vision

router = APIRouter()
for module in (system, security, agent, computer, vision, apps, files, browser, memory, logs):
    router.include_router(module.router)

__all__ = ["router"]
