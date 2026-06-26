from __future__ import annotations

import asyncio
import logging

from prometheus_client import start_http_server

from pulsepay.config import settings
from pulsepay.messaging.kafka_client import KafkaEventConsumer
from pulsepay.messaging.topics import Topics
from pulsepay.services.audit.logger import AuditLogger
from pulsepay.storage.db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run() -> None:
    init_db()
    start_http_server(8000)

    consumer = KafkaEventConsumer(Topics.ALL, settings.kafka_bootstrap_servers, group_id="audit-service")
    await consumer.start()
    audit_logger = AuditLogger(repo_factory=SessionLocal)

    logger.info("audit service consuming %s", Topics.ALL)
    try:
        async for event in consumer:
            try:
                await audit_logger.handle_event(event)
            except Exception:
                logger.exception("failed to record audit event %s", event.get("key"))
    finally:
        await consumer.stop()


if __name__ == "__main__":
    asyncio.run(run())
