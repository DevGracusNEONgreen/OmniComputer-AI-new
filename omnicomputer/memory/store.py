"""Trwała, lokalna pamięć wykonanych zadań (JSON, bez danych prywatnych)."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class MemoryStore:
    def __init__(self, path: Path, max_entries: int = 500):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_entries = max_entries
        self._lock = threading.Lock()
        if not self.path.exists():
            self.path.write_text("[]", encoding="utf-8")

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def remember(self, task: dict[str, Any]) -> dict[str, Any]:
        entry = {
            "id": task.get("id"),
            "goal": task.get("goal", ""),
            "status": task.get("status", ""),
            "steps": task.get("total_steps", 0),
            "error": task.get("error"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "result_summary": [
                {"action": r.get("action"), "status": r.get("status")}
                for r in task.get("results", [])
            ][-20:],
        }
        with self._lock:
            entries = self._load()
            entries.append(entry)
            entries = entries[-self.max_entries :]
            self.path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        return entry

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            entries = self._load()
        return list(reversed(entries[-limit:]))

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        needle = query.casefold()
        with self._lock:
            entries = self._load()
        return [
            e for e in reversed(entries)
            if needle in e.get("goal", "").casefold()
        ][:limit]

    def clear(self) -> int:
        with self._lock:
            count = len(self._load())
            self.path.write_text("[]", encoding="utf-8")
        return count
