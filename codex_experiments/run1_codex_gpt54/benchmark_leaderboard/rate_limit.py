from __future__ import annotations

import asyncio
from collections import deque
from time import monotonic


class AsyncRateLimiter:
    def __init__(self, *, max_calls: int, period_seconds: float = 1.0) -> None:
        self.max_calls = max_calls
        self.period_seconds = period_seconds
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = monotonic()
                while self._timestamps and now - self._timestamps[0] >= self.period_seconds:
                    self._timestamps.popleft()
                if len(self._timestamps) < self.max_calls:
                    self._timestamps.append(now)
                    return
                delay = self.period_seconds - (now - self._timestamps[0])
                await asyncio.sleep(max(delay, 0.0))

