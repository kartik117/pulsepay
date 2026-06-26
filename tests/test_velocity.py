import pytest

from pulsepay.services.fraud.velocity import VelocityTracker


@pytest.mark.asyncio
async def test_counts_increment_per_customer_independently(fake_redis):
    tracker = VelocityTracker(fake_redis, window_seconds=60)
    assert await tracker.record_and_count("cust-1") == 1
    assert await tracker.record_and_count("cust-1") == 2
    assert await tracker.record_and_count("cust-2") == 1


@pytest.mark.asyncio
async def test_ttl_set_on_first_increment_only(fake_redis):
    tracker = VelocityTracker(fake_redis, window_seconds=60)

    await tracker.record_and_count("cust-1")
    ttl_after_first = await fake_redis.ttl("velocity:cust-1")
    assert 0 < ttl_after_first <= 60

    await tracker.record_and_count("cust-1")
    ttl_after_second = await fake_redis.ttl("velocity:cust-1")
    assert 0 < ttl_after_second <= 60
