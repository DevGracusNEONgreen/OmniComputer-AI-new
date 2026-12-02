"""Niezmienialny (hash-chain) dziennik wszystkich działań agenta."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SENSITIVE_KEYS = {"password", "token", "api_key", "apikey", "secret", "content", "text", "data"}


def redact(params: dict[str, Any] | None) -> dict[str, Any]:
    """Usuwa potencjalnie prywatne wartości z parametrów zapisywanych w logu."""
    if not params:
        return {}
    out: dict[str, Any] = {}
    for key, value in params.items():
        if key.lower() in SENSITIVE_KEYS:
            out[key] = f"<redacted:{len(str(value))} chars>"
        elif isinstance(value, dict):
            out[key] = redact(value)
        elif isinstance(value, (list, tuple)):
            out[key] = [redact({"v": v})["v"] if isinstance(v, dict) else v for v in value[:20]]
        else:
            out[key] = value
    return out


class AuditLog:
    """Dopisywalny dziennik JSONL z łańcuchem SHA-256 (wykrywanie modyfikacji)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._last_hash = "0" * 64
        self._count = 0
        if self.path.exists():
            try:
                for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.strip():
                        record = json.loads(line)
                        self._last_hash = record.get("hash", self._last_hash)
                        self._count += 1
            except (OSError, json.JSONDecodeError):
                pass

    def record(
        self,
        action: str,
        *,
        category: str = "read",
        params: dict[str, Any] | None = None,
        result: Any = None,
        status: str = "ok",
        risk: str = "low",
        actor: str = "local",
        approved_by: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "seq": self._count + 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "category": category,
            "params": redact(params),
            "result": redact(result if isinstance(result, dict) else {"value": result}),
            "status": status,
            "risk": risk,
            "actor": actor,
            "approved_by": approved_by,
            "error": error,
            "prev_hash": self._last_hash,
        }
        payload = json.dumps(entry, ensure_ascii=False, sort_keys=True)
        entry["hash"] = hashlib.sha256(f"{self._last_hash}{payload}".encode("utf-8")).hexdigest()
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True)

        with self._lock:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
                fh.flush()
            self._last_hash = entry["hash"]
            self._count += 1
        return entry

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        if not self.path.exists() or limit <= 0:
            return []
        with self._lock:
            lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        records = []
        for line in lines[-limit:]:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return list(reversed(records))

    def verify_integrity(self) -> tuple[bool, int]:
        """Sprawdza łańcuch hashów. Zwraca (czy_poprawny, liczba_wpisów)."""
        if not self.path.exists():
            return True, 0
        previous = "0" * 64
        count = 0
        for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                return False, count
            expected = entry.get("hash")
            check = {k: v for k, v in entry.items() if k != "hash"}
            payload = json.dumps(check, ensure_ascii=False, sort_keys=True)
            if entry.get("prev_hash") != previous:
                return False, count
            if hashlib.sha256(f"{previous}{payload}".encode("utf-8")).hexdigest() != expected:
                return False, count
            previous = expected
            count += 1
        return True, count
