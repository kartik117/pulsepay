import fakeredis
import pytest
from fastapi.testclient import TestClient

import pulsepay.services.gateway.main as gateway_main


class FakeProducer:
    def __init__(self, *_args, **_kwargs):
        self.published = []

    async def start(self):
        pass

    async def stop(self):
        pass

    async def publish(self, topic, key, value):
        self.published.append((topic, key, value))


@pytest.fixture
def client(monkeypatch, session_factory):
    # The real lifespan calls init_db() against the Postgres engine and
    # starts a real Kafka producer -- neither exists in the test
    # environment, so both get swapped for fakes scoped to this test.
    monkeypatch.setattr(gateway_main, "init_db", lambda: None)
    monkeypatch.setattr(gateway_main, "SessionLocal", session_factory)
    monkeypatch.setattr(gateway_main.redis, "from_url", lambda *a, **k: fakeredis.FakeAsyncRedis(decode_responses=True))
    monkeypatch.setattr(gateway_main, "KafkaEventProducer", FakeProducer)

    with TestClient(gateway_main.app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_and_fetch_payment(client):
    response = client.post(
        "/payments",
        json={"customer_id": "cust-1", "amount": "100.00", "currency": "USD", "merchant_id": "merch-1"},
    )
    assert response.status_code == 202
    payment_id = response.json()["payment_id"]
    assert response.json()["status"] == "pending"

    fetched = client.get(f"/payments/{payment_id}")
    assert fetched.status_code == 200
    assert fetched.json()["customer_id"] == "cust-1"
    assert fetched.json()["status"] == "pending"


def test_get_unknown_payment_is_404(client):
    response = client.get("/payments/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_idempotency_key_returns_cached_result_without_creating_a_second_payment(client):
    headers = {"Idempotency-Key": "retry-key-1"}
    body = {"customer_id": "cust-1", "amount": "50.00", "currency": "USD", "merchant_id": "merch-1"}

    first = client.post("/payments", json=body, headers=headers)
    second = client.post("/payments", json=body, headers=headers)

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json() == second.json()
