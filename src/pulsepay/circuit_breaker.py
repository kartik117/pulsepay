"""Circuit breaker around the payment service's synchronous call out to
the fraud-scoring service.

Without this, a slow or down fraud service backs up every in-flight
payment behind it -- one dependency failing turns into the whole
pipeline stalling. aiobreaker trips open after `fail_max` consecutive
failures and stops calling out entirely for `timeout_duration`, so
payments fall back to `pending_manual_review` immediately instead of
queuing behind a dependency that isn't coming back soon.

Using aiobreaker rather than the more common pybreaker on purpose:
pybreaker's decorator calls the wrapped function and inspects the
return value synchronously, so wrapping an `async def` with it never
actually awaits the coroutine -- it "succeeds" immediately because
returning an un-awaited coroutine object doesn't raise, and the breaker
never sees the failures it exists to catch. aiobreaker's CircuitBreaker
awaits the coroutine itself, so failures during the await are the ones
that count toward `fail_max`.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import httpx
from aiobreaker import CircuitBreaker, CircuitBreakerError, CircuitBreakerListener

from pulsepay.config import settings
from pulsepay.metrics import circuit_breaker_state_changes_total
from pulsepay.models.schemas import FraudCheckResult

logger = logging.getLogger(__name__)


class FraudServiceUnavailable(Exception):
    pass


class _LoggingListener(CircuitBreakerListener):
    """aiobreaker passes state *objects* (CircuitClosedState,
    CircuitOpenState, ...) to this callback, not the CircuitBreakerState
    enum directly -- each wraps the enum value in its own `.state`
    attribute. Calling `.name` on the object itself raises AttributeError;
    found by actually tripping the breaker against a live container, since
    no unit test exercised this listener (the breaker tests construct a
    bare CircuitBreaker with no listeners attached).
    """

    def state_change(self, cb, old_state, new_state):
        old_name, new_name = old_state.state.name, new_state.state.name
        logger.warning("circuit breaker %s: %s -> %s", cb.name, old_name, new_name)
        circuit_breaker_state_changes_total.labels(new_state=new_name).inc()


def make_fraud_breaker() -> CircuitBreaker:
    return CircuitBreaker(
        fail_max=settings.circuit_breaker_fail_max,
        timeout_duration=timedelta(seconds=settings.circuit_breaker_reset_timeout_seconds),
        name="fraud-service",
        listeners=[_LoggingListener()],
    )


fraud_breaker = make_fraud_breaker()


async def call_fraud_service(
    client: httpx.AsyncClient, breaker: CircuitBreaker, payment_id, customer_id: str, amount
) -> FraudCheckResult:
    @breaker
    async def _call() -> FraudCheckResult:
        try:
            response = await client.post(
                f"{settings.fraud_service_url}/score",
                json={
                    "payment_id": str(payment_id),
                    "customer_id": customer_id,
                    "amount": str(amount),
                },
                timeout=2.0,
            )
            response.raise_for_status()
            return FraudCheckResult.model_validate(response.json())
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            raise FraudServiceUnavailable(str(exc)) from exc

    try:
        return await _call()
    except CircuitBreakerError as exc:
        raise FraudServiceUnavailable("circuit open") from exc
