"""Kontrola przeglądarki przez Playwright — opcjonalna, wymaga osobnej zgody."""

from __future__ import annotations

import threading
from typing import Any
from urllib.parse import urlparse

from ..config import Settings
from ..logging import get_logger
from ..security.audit import AuditLog
from ..security.permissions import PermissionDenied, PermissionManager

log = get_logger("browser.controller")


class BrowserController:
    """Leniwie inicjalizuje Playwright. Nie instaluje przeglądarki automatycznie."""

    def __init__(self, settings: Settings, permissions: PermissionManager, audit: AuditLog):
        self.settings = settings
        self.permissions = permissions
        self.audit = audit
        self._lock = threading.RLock()
        self._playwright = None
        self._browser = None
        self._page = None

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.permissions.browser_enabled,
            "available": self._has_playwright(),
            "page_url": getattr(self._page, "url", None) if self._page else None,
        }

    @staticmethod
    def _has_playwright() -> bool:
        try:
            import playwright  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_page(self):
        if self._page and not self._page.is_closed():
            return self._page
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError("Playwright nie jest zainstalowany: pip install playwright && playwright install chromium") from exc
        with self._lock:
            if self._page and not self._page.is_closed():
                return self._page
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=False)
            context = self._browser.new_context()
            self._page = context.new_page()
            return self._page

    @staticmethod
    def _validate_url(url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https", "file"} or not parsed.netloc and parsed.scheme != "file":
            raise ValueError(f"Nieobsługiwany adres URL: {url}")
        return url

    def open_url(self, url: str, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("open_url", {"url": url}, actor=actor)
        url = self._validate_url(url)
        page = self._get_page()
        response = page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        result = {"url": page.url, "status": response.status if response else None, "title": page.title()}
        self.audit.record("browser.open", params={"url": url}, result=result, risk="medium", actor=actor)
        return result

    def get_text(self, selector: str = "body", actor: str = "local") -> dict[str, Any]:
        self.permissions.check("open_url", {"selector": selector}, actor=actor)
        page = self._get_page()
        text = page.locator(selector).first.inner_text(timeout=10_000)
        result = {"selector": selector, "text": text[:20_000], "url": page.url}
        self.audit.record("browser.text", params={"selector": selector}, result={"url": page.url, "chars": len(text)}, actor=actor)
        return result

    def click(self, selector: str, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("browser_click", {"selector": selector}, actor=actor)
        page = self._get_page()
        page.locator(selector).first.click(timeout=10_000)
        result = {"selector": selector, "clicked": True, "url": page.url}
        self.audit.record("browser.click", params={"selector": selector}, result=result, risk="medium", actor=actor)
        return result

    def fill(self, selector: str, value: str, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("browser_fill", {"selector": selector}, actor=actor)
        page = self._get_page()
        page.locator(selector).first.fill(value, timeout=10_000)
        result = {"selector": selector, "filled": True, "url": page.url}
        self.audit.record("browser.fill", params={"selector": selector}, result=result, risk="medium", actor=actor)
        return result

    def close(self) -> None:
        with self._lock:
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
            self._page = self._browser = self._playwright = None
