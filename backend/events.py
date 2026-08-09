# backend/events.py

import queue
import threading
from typing import Any, Optional

_SENTINEL = object()


class SessionEventBus:
    """Thread-safe pub/sub bridging the sync LangGraph worker thread (agent
    execution is blocking) and the async WebSocket handler that streams live
    agent status ("Supervisor thinking...", "Researcher searching...", ...)
    to the React dashboard.

    The worker thread calls publish()/close() directly. The WebSocket
    coroutine calls get_blocking() via asyncio.to_thread() so it can await
    without blocking the event loop.
    """

    def __init__(self):
        self._queues: dict[str, "queue.Queue[Any]"] = {}
        self._lock = threading.Lock()

    def _get_queue(self, session_id: str) -> "queue.Queue[Any]":
        with self._lock:
            if session_id not in self._queues:
                self._queues[session_id] = queue.Queue()
            return self._queues[session_id]

    def publish(self, session_id: str, event: dict) -> None:
        self._get_queue(session_id).put(event)

    def close(self, session_id: str) -> None:
        self._get_queue(session_id).put(_SENTINEL)

    def get_blocking(self, session_id: str, timeout: float) -> Optional[dict]:
        """Blocks up to `timeout` seconds for the next event.

        Raises queue.Empty on timeout (caller uses this to send a
        keep-alive ping without tearing down the connection). Returns None
        once the stream has been closed - no more events will arrive.
        """
        item = self._get_queue(session_id).get(timeout=timeout)
        if item is _SENTINEL:
            with self._lock:
                self._queues.pop(session_id, None)
            return None
        return item


event_bus = SessionEventBus()
