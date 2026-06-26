from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from aiobreaker import CircuitBreaker

from pulsepay.services.payment.processor import PaymentProcessor
from pulsepay.storage.repository import PaymentRepository


class FakeProducer:
    def __init__(self):
        self.published = []

    async def publish(self, topic, key, value):
        self.published.append((topic, key, value))


def _make_processor(session_factory, transport_handler, fail_max=5):
    breaker = CircuitBreaker(fail_max=fail_max, timeout_duration=timedelta(seconds=30), name="test")
    client = httpx.AsyncClient(transport=httpx.MockTransport(transport_handler))
    producer = FakeProducer()
    return PaymentProcessor(session_factory, producer, breaker, client), producer


def _seed_payment(session_factory, customer_id="cust-1", amount=Decimal("100")):
    with session_factory() as session:
        repo = PaymentRepository(session)
        payment = repo.create(customer_id=customer_id, merchant_id="merch-1", amount=amount, currency="USD")
        return payment.id


@pytest.mark.asyncio
async def test_clear_payment_is_marked_processed(session_factory):
    payment_id = _seed_payment(session_factory)

    def handler(request):
        return httpx.Response(
            200, json={"payment_id": str(payment_id), "risk_score": 0.1, "flagged": False, "reasons": []}
        )

    processor, producer = _make_processor(session_factory, handler)
    event = {"value": {"payment_id": str(payment_id), "customer_id": "cust-1", "amount": "100"}}
    await processor.handle_requested_event(event)

    with session_factory() as session:
        payment = PaymentRepository(session).get(payment_id)
        assert payment.status == "processed"
        assert float(payment.risk_score) == pytest.approx(0.1)

    assert len(producer.published) == 1
    topic, _key, value = producer.published[0]
    assert topic == "payments.processed"
    assert value["status"] == "processed"


@pytest.mark.asyncio
async def test_flagged_payment_is_marked_flagged(session_factory):
    payment_id = _seed_payment(session_factory, amount=Decimal("6000"))

    def handler(request):
        return httpx.Response(
            200,
            json={
                "payment_id": str(payment_id),
                "risk_score": 0.8,
                "flagged": True,
                "reasons": ["amount exceeds single-transaction threshold of 5000"],
            },
        )

    processor, producer = _make_processor(session_factory, handler)
    event = {"value": {"payment_id": str(payment_id), "customer_id": "cust-1", "amount": "6000"}}
    await processor.handle_requested_event(event)

    with session_factory() as session:
        payment = PaymentRepository(session).get(payment_id)
        assert payment.status == "flagged"

    assert producer.published[0][0] == "payments.flagged"


@pytest.mark.asyncio
async def test_fraud_service_down_routes_to_manual_review_instead_of_blocking(session_factory):
    payment_id = _seed_payment(session_factory)

    def handler(request):
        return httpx.Response(503)

    processor, producer = _make_processor(session_factory, handler, fail_max=1)
    event = {"value": {"payment_id": str(payment_id), "customer_id": "cust-1", "amount": "100"}}
    await processor.handle_requested_event(event)

    with session_factory() as session:
        payment = PaymentRepository(session).get(payment_id)
        assert payment.status == "pending_manual_review"

    topic, _key, value = producer.published[0]
    assert topic == "payments.flagged"
    assert "manual review" in value["reasons"][0]
