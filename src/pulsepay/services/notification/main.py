from __future__ import annotations

import asyncio
import logging

from prometheus_client import start_http_server

from pulsepay.config import settings
from pulsepay.messaging.kafka_client import KafkaEventConsumer
from pulsepay.messaging.topics import Topics
from pulsepay.services.notification.notifier import Notifier
from pulsepay.storage.db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run() -> None:
    init_db()
    start_http_server(8000)

    consumer = KafkaEventConsumer(
        (Topics.PAYMENTS_PROCESSED, Topics.PAYMENTS_FLAGGED),
        settings.kafka_bootstrap_servers,
        group_id="notification-service",
    )
    await consumer.start()
    notifier = Notifier(repo_factory=SessionLocal)

    logger.info("notification service consuming %s, %s", Topics.PAYMENTS_PROCESSED, Topics.PAYMENTS_FLAGGED)
    try:
        async for event in consumer:
            try:
                await notifier.handle_event(event)
            except Exception:
                logger.exception("failed to notify for event %s", event.get("key"))
    finally:
        await consumer.stop()


if __name__ == "__main__":
    asyncio.run(run())
