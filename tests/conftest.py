"""Wspólne fixture'y: izolowana konfiguracja i prawdziwa aplikacja TestClient."""

from __future__ import annotations

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from omnicomputer.api.app import create_app
from omnicomputer.api.deps import Services, create_services
from omnicomputer.config import Settings


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        workspace_dir=tmp_path / "workspace",
        host="127.0.0.1",
        port=8765,
        api_token="test-token-local-only",
        llm_base_url="",
        llm_api_key="",
        log_level="WARNING",
    )


@pytest.fixture
def services(settings: Settings) -> Iterator[Services]:
    created = create_services(settings, token=settings.api_token)
    yield created
    if created.browser:
        created.browser.close()
    created.engine._pool.shutdown(wait=False, cancel_futures=True)


@pytest.fixture
def client(services: Services, settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings=settings, services=services, start_hotkey=False)
    with TestClient(app) as test_client:
        test_client.headers.update({"X-API-Key": settings.api_token})
        yield test_client


def wait_for(predicate, timeout: float = 10.0, interval: float = 0.1):
    """Pomocnicze oczekiwanie na asynchroniczny task agenta."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    raise AssertionError("Warunek nie został spełniony przed upływem czasu")
