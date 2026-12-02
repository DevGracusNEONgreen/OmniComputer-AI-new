"""Magistrala zdarzeń (WebSocket) między agentem a interfejsem użytkownika."""

from __future__ import annotations

import asyncio
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class Event:
    type: str
    data: dict[str, Any]
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "type": self.type, "timestamp": self.timestamp, "data": self.data}


class EventBus:
    """Prosta, bezpieczna wątkowo magistrala pub/sub dla wielu klientów WS."""

    def __init__(self, history_size: int = 500, queue_size: int = 250):
        self._subscribers: list[tuple[asyncio.Queue[Event], asyncio.AbstractEventLoop]] = []
        self._history: deque[Event] = deque(maxlen=history_size)
        self._queue_size = queue_size
        self._lock = asyncio.Lock()

    async def subscribe(self) -> asyncio.Queue[Event]:
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=self._queue_size)
        async with self._lock:
            self._subscribers.append((queue, asyncio.get_running_loop()))
        # powtórka ostatnich zdarzeń, aby UI miało kontekst po podłączeniu
        for event in list(self._history)[-50:]:
            self._put(queue, event)
        return queue

    async def unsubscribe(self, queue: asyncio.Queue[Event]) -> None:
        async with self._lock:
            self._subscribers = [(q, loop) for q, loop in self._subscribers if q is not queue]

    @staticmethod
    def _put(queue: asyncio.Queue[Event], event: Event) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    def publish(self, event_type: str, data: dict[str, Any] | None = None) -> Event:
        event = Event(type=event_type, data=data or {})
        self._history.append(event)
        for queue, loop in list(self._subscribers):
            if loop.is_closed():
                continue
            try:
                loop.call_soon_threadsafe(self._put, queue, event)
            except RuntimeError:
                pass
        return event

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        return [e.to_dict() for e in list(self._history)[-limit:]]
