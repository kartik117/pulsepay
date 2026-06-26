"""Fixed-window velocity counter, not a true sliding window.

A real sliding window (e.g. a Redis sorted set of timestamps, trimmed on
every read) gives an exact count over the trailing N seconds. INCR +
EXPIRE is cheaper -- one round trip instead of a ZADD/ZREMRANGEBYSCORE/
ZCARD pipeline -- at the cost of undercounting near window boundaries
(a burst split across two windows looks like two small bursts instead
of one big one). Acceptable for a v1 fraud signal that already has
amount-based rules doing most of the work; worth revisiting if velocity
becomes the primary signal.
"""

from __future__ import annotations

import redis.asyncio as redis

WINDOW_SECONDS = 60


class VelocityTracker:
    def __init__(self, client: redis.Redis, window_seconds: int = WINDOW_SECONDS) -> None:
        self._client = client
        self._window = window_seconds

    @staticmethod
    def _key(customer_id: str) -> str:
        return f"velocity:{customer_id}"

    async def record_and_count(self, customer_id: str) -> int:
        key = self._key(customer_id)
        count = await self._client.incr(key)
        if count == 1:
            await self._client.expire(key, self._window)
        return count
