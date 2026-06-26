from __future__ import annotations

import asyncio
import logging

import httpx
from prometheus_client import start_http_server

from pulsepay.circuit_breaker import make_fraud_breaker
from pulsepay.config import settings
from pulsepay.messaging.kafka_client import KafkaEventConsumer, KafkaEventProducer
from pulsepay.messaging.topics import Topics
from pulsepay.services.payment.processor import PaymentProcessor
from pulsepay.storage.db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run() -> None:
    init_db()
    start_http_server(8000)

    producer = KafkaEventProducer(settings.kafka_bootstrap_servers)
    consumer = KafkaEventConsumer(
        (Topics.PAYMENTS_REQUESTED,), settings.kafka_bootstrap_servers, group_id="payment-service"
    )
    await producer.start()
    await consumer.start()

    processor = PaymentProcessor(
        repo_factory=SessionLocal,
        producer=producer,
        breaker=make_fraud_breaker(),
        http_client=httpx.AsyncClient(),
    )

    logger.info("payment service consuming %s", Topics.PAYMENTS_REQUESTED)
    try:
        async for event in consumer:
            try:
                await processor.handle_requested_event(event)
            except Exception:
                logger.exception("failed to process event %s", event.get("key"))
    finally:
        await consumer.stop()
        await producer.stop()


if __name__ == "__main__":
    asyncio.run(run())
