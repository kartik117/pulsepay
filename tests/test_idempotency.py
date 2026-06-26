import pytest

from pulsepay.idempotency import IdempotencyStore


@pytest.mark.asyncio
async def test_first_claim_succeeds_second_does_not(fake_redis):
    store = IdempotencyStore(fake_redis, ttl_seconds=60)
    assert await store.claim("key-1") is True
    assert await store.claim("key-1") is False
    assert await store.claim("key-2") is True


@pytest.mark.asyncio
async def test_cached_result_round_trips(fake_redis):
    store = IdempotencyStore(fake_redis, ttl_seconds=60)
    assert await store.get_cached("key-1") is None

    await store.store_result("key-1", {"payment_id": "abc", "status": "processed"})

    assert await store.get_cached("key-1") == {"payment_id": "abc", "status": "processed"}
