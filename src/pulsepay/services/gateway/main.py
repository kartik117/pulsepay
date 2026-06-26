from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from uuid import UUID

import redis.asyncio as redis
from fastapi import FastAPI, Header, HTTPException
from prometheus_client import make_asgi_app
from starlette.responses import JSONResponse

from pulsepay.config import settings
from pulsepay.idempotency import IdempotencyStore
from pulsepay.messaging.kafka_client import KafkaEventProducer
from pulsepay.messaging.topics import Topics
from pulsepay.metrics import payments_received_total
from pulsepay.models.schemas import PaymentRequest
from pulsepay.storage.db import SessionLocal, init_db
from pulsepay.storage.repository import PaymentRepository

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.redis = redis.from_url(settings.redis_url, decode_responses=True)
    app.state.idempotency = IdempotencyStore(app.state.redis, settings.idempotency_ttl_seconds)
    app.state.producer = KafkaEventProducer(settings.kafka_bootstrap_servers)
    await app.state.producer.start()
    yield
    await app.state.producer.stop()
    await app.state.redis.aclose()


app = FastAPI(title="pulsepay-gateway", lifespan=lifespan)
app.mount("/metrics", make_asgi_app())


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/payments", status_code=202)
async def create_payment(
    request: PaymentRequest, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")
) -> JSONResponse:
    if idempotency_key:
        cached = await app.state.idempotency.get_cached(idempotency_key)
        if cached is not None:
            return JSONResponse(cached, status_code=202)

        claimed = await app.state.idempotency.claim(idempotency_key)
        if not claimed:
            # Lost the race to another in-flight request for the same key.
            # Its result isn't written yet -- ask the client to retry rather
            # than block this request on the other one finishing.
            raise HTTPException(status_code=409, detail="request with this idempotency key is in flight")

    with SessionLocal() as session:
        repo = PaymentRepository(session)
        payment = repo.create(
            customer_id=request.customer_id,
            merchant_id=request.merchant_id,
            amount=request.amount,
            currency=request.currency,
        )

    await app.state.producer.publish(
        Topics.PAYMENTS_REQUESTED,
        key=str(payment.id),
        value={
            "payment_id": str(payment.id),
            "customer_id": payment.customer_id,
            "merchant_id": payment.merchant_id,
            "amount": str(payment.amount),
            "currency": payment.currency,
        },
    )
    payments_received_total.labels(merchant_id=payment.merchant_id).inc()

    result = {"payment_id": str(payment.id), "status": payment.status}
    if idempotency_key:
        await app.state.idempotency.store_result(idempotency_key, result)

    return JSONResponse(result, status_code=202)


@app.get("/payments/{payment_id}")
async def get_payment(payment_id: UUID) -> dict:
    with SessionLocal() as session:
        repo = PaymentRepository(session)
        payment = repo.get(payment_id)
        if payment is None:
            raise HTTPException(status_code=404, detail="payment not found")
        return {
            "payment_id": str(payment.id),
            "customer_id": payment.customer_id,
            "merchant_id": payment.merchant_id,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "status": payment.status,
            "risk_score": float(payment.risk_score) if payment.risk_score is not None else None,
            "created_at": payment.created_at.isoformat(),
        }
