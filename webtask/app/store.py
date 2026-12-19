"""In-memory task/batch/callback storage.

The service is intentionally stateless on disk: results are kept in memory so
the platform can be the source of truth. Restart resets everything, which is
acceptable for the single-node deployment described in the README.
"""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime


class Store:
    def __init__(self, callback_log_limit: int = 500) -> None:
        self._lock = asyncio.Lock()
        self._results: dict[str, dict] = {}
        self._batches: dict[int, str] = {}
        self._callbacks: deque[dict] = deque(maxlen=callback_log_limit)

    async def put_result(self, task_id: str, payload: dict) -> None:
        async with self._lock:
            self._results[task_id] = payload

    async def get_result(self, task_id: str) -> dict | None:
        async with self._lock:
            return self._results.get(task_id)

    async def list_results(self) -> list[dict]:
        """All stored results (single-image and video), for the dashboard.

        Returns the stored payload references, not copies: callers must only
        read them.
        """
        async with self._lock:
            return list(self._results.values())

    async def begin_batch(self, batch_id: int) -> str | None:
        """Return None when accepted, or the conflicting state."""
        async with self._lock:
            state = self._batches.get(batch_id)
            if state is not None:
                return state
            self._batches[batch_id] = "processing"
            return None

    async def finish_batch(self, batch_id: int) -> None:
        async with self._lock:
            self._batches[batch_id] = "completed"

    async def get_batch(self, batch_id: int) -> str | None:
        async with self._lock:
            return self._batches.get(batch_id)

    async def add_callback(self, payload: dict, status: str) -> None:
        async with self._lock:
            self._callbacks.append(
                {
                    "at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "status": status,
                    "payload": payload,
                }
            )

    async def get_callbacks(self, limit: int = 50) -> list[dict]:
        async with self._lock:
            items = list(self._callbacks)
        return items[-limit:][::-1]
