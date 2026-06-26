import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from aiobreaker import CircuitBreaker

from pulsepay.circuit_breaker import FraudServiceUnavailable, _LoggingListener, call_fraud_service
from pulsepay.metrics import circuit_breaker_state_changes_total


def _ok_response(payment_id, risk_score=0.1):
    return httpx.Response(
        200, json={"payment_id": str(payment_id), "risk_score": risk_score, "flagged": False, "reasons": []}
    )


@pytest.mark.asyncio
async def test_breaker_opens_after_fail_max_and_short_circuits_without_calling_out():
    calls = {"n": 0}

    def always_fails(request):
        calls["n"] += 1
        return httpx.Response(503)

    client = httpx.AsyncClient(transport=httpx.MockTransport(always_fails))
    breaker = CircuitBreaker(fail_max=2, timeout_duration=timedelta(seconds=60), name="test")

    for _ in range(2):
        with pytest.raises(FraudServiceUnavailable):
            await call_fraud_service(client, breaker, uuid4(), "cust-1", Decimal("10"))
    assert calls["n"] == 2

    # Breaker is open now. This call must fail immediately without
    # reaching the transport at all -- that's the entire point of a
    # breaker over a plain retry: stop calling a dependency that's down.
    with pytest.raises(FraudServiceUnavailable):
        await call_fraud_service(client, breaker, uuid4(), "cust-1", Decimal("10"))
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_breaker_half_opens_after_timeout_and_recovers_on_success():
    calls = {"n": 0}
    failing = {"v": True}

    def handler(request):
        calls["n"] += 1
        if failing["v"]:
            return httpx.Response(503)
        return _ok_response(uuid4())

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    breaker = CircuitBreaker(fail_max=1, timeout_duration=timedelta(milliseconds=100), name="test")

    with pytest.raises(FraudServiceUnavailable):
        await call_fraud_service(client, breaker, uuid4(), "cust-1", Decimal("10"))
    assert calls["n"] == 1

    # Still open immediately after tripping -- the timeout hasn't elapsed.
    with pytest.raises(FraudServiceUnavailable):
        await call_fraud_service(client, breaker, uuid4(), "cust-1", Decimal("10"))
    assert calls["n"] == 1

    await asyncio.sleep(0.15)
    failing["v"] = False

    result = await call_fraud_service(client, breaker, uuid4(), "cust-1", Decimal("10"))
    assert result.risk_score == 0.1
    assert calls["n"] == 2  # the half-open trial call did reach the transport


@pytest.mark.asyncio
async def test_logging_listener_handles_real_state_objects_without_raising():
    """Regression test for a bug only found by tripping a live breaker:
    aiobreaker hands the listener CircuitClosedState/CircuitOpenState
    *objects*, not the CircuitBreakerState enum directly, so `.name` on
    the object itself raises AttributeError. None of the tests above
    attach a listener, so they couldn't have caught this -- this one
    specifically exercises _LoggingListener the way make_fraud_breaker()
    actually wires it up.
    """

    def always_fails(request):
        return httpx.Response(503)

    client = httpx.AsyncClient(transport=httpx.MockTransport(always_fails))
    breaker = CircuitBreaker(fail_max=1, timeout_duration=timedelta(seconds=60), name="test", listeners=[_LoggingListener()])

    before = circuit_breaker_state_changes_total.labels(new_state="OPEN")._value.get()
    with pytest.raises(FraudServiceUnavailable):
        await call_fraud_service(client, breaker, uuid4(), "cust-1", Decimal("10"))
    after = circuit_breaker_state_changes_total.labels(new_state="OPEN")._value.get()

    assert after == before + 1
