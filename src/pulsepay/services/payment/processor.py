from __future__ import annotations

import logging
import time
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
from aiobreaker import CircuitBreaker

from pulsepay.circuit_breaker import FraudServiceUnavailable, call_fraud_service
from pulsepay.messaging.kafka_client import EventProducer
from pulsepay.messaging.topics import Topics
from pulsepay.metrics import payment_processing_duration_seconds, payments_processed_total
from pulsepay.models.schemas import PaymentStatus
from pulsepay.storage.repository import PaymentRepository

logger = logging.getLogger(__name__)


class PaymentProcessor:
    """Consumes `payments.requested` events, scores them via the
    breaker-protected fraud service, persists the terminal status, and
    publishes the corresponding outcome event for the notification and
    audit services to pick up.

    Repository, producer, breaker, and HTTP client are all injected so
    tests can swap in an in-memory session / fake producer / a breaker
    with a tiny fail_max, without needing a real Postgres, Kafka, or
    fraud service running.
    """

    def __init__(
        self,
        repo_factory,
        producer: EventProducer,
        breaker: CircuitBreaker,
        http_client: httpx.AsyncClient,
    ) -> None:
        self._repo_factory = repo_factory
        self._producer = producer
        self._breaker = breaker
        self._http_client = http_client

    async def handle_requested_event(self, event: dict[str, Any]) -> None:
        value = event["value"]
        payment_id = UUID(value["payment_id"])
        customer_id = value["customer_id"]
        amount = Decimal(value["amount"])

        start = time.monotonic()
        try:
            result = await call_fraud_service(
                self._http_client, self._breaker, payment_id, customer_id, amount
            )
        except FraudServiceUnavailable as exc:
            logger.warning("fraud service unavailable for payment %s: %s", payment_id, exc)
            await self._finalize(
                payment_id,
                PaymentStatus.PENDING_MANUAL_REVIEW,
                risk_score=None,
                topic=Topics.PAYMENTS_FLAGGED,
                reasons=["fraud service unavailable; routed to manual review"],
            )
            payment_processing_duration_seconds.observe(time.monotonic() - start)
            return

        status = PaymentStatus.FLAGGED if result.flagged else PaymentStatus.PROCESSED
        topic = Topics.PAYMENTS_FLAGGED if result.flagged else Topics.PAYMENTS_PROCESSED
        await self._finalize(payment_id, status, result.risk_score, topic, result.reasons)
        payment_processing_duration_seconds.observe(time.monotonic() - start)

    async def _finalize(
        self,
        payment_id: UUID,
        status: PaymentStatus,
        risk_score: float | None,
        topic: str,
        reasons: list[str],
    ) -> None:
        with self._repo_factory() as session:
            repo = PaymentRepository(session)
            payment = repo.update_status(payment_id, status.value, risk_score)

        await self._producer.publish(
            topic,
            key=str(payment_id),
            value={
                "payment_id": str(payment_id),
                "customer_id": payment.customer_id,
                "amount": str(payment.amount),
                "status": status.value,
                "risk_score": risk_score,
                "reasons": reasons,
            },
        )
        payments_processed_total.labels(status=status.value).inc()
