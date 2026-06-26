"""Redis-backed idempotency store for the gateway.

A client retrying a POST /payments after a timeout shouldn't create a
second payment -- it should get back the exact response from the first
attempt. SETNX gives us an atomic "claim this key or tell me who already
has it" primitive, which is the whole trick: the *first* request to
claim a key proceeds, every other request for the same key gets the
cached response instead of re-running the handler.
"""

from __future__ import annotations

import json
from typing import Any

import redis.asyncio as redis


class IdempotencyStore:
    def __init__(self, client: redis.Redis, ttl_seconds: int) -> None:
        self._client = client
        self._ttl = ttl_seconds

    @staticmethod
    def _key(idempotency_key: str) -> str:
        return f"idempotency:{idempotency_key}"

    async def get_cached(self, idempotency_key: str) -> dict[str, Any] | None:
        raw = await self._client.get(self._key(idempotency_key))
        return json.loads(raw) if raw else None

    async def claim(self, idempotency_key: str) -> bool:
        """Returns True if this call won the race and should proceed,
        False if another request already claimed the key first."""
        return bool(
            await self._client.set(self._key(idempotency_key), "{}", nx=True, ex=self._ttl)
        )

    async def store_result(self, idempotency_key: str, result: dict[str, Any]) -> None:
        await self._client.set(self._key(idempotency_key), json.dumps(result), ex=self._ttl)
