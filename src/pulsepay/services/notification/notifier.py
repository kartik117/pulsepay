from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any
from uuid import UUID

from pulsepay.storage.repository import NotificationRepository

logger = logging.getLogger(__name__)

MESSAGES = {
    "processed": "Your payment of ${amount} was processed successfully.",
    "flagged": "Your payment of ${amount} requires manual review before it can be completed.",
}


class Notifier:
    """Turns terminal payment events into a customer-facing notification.

    There's no real email/SMS provider wired up -- the "send" is a log
    line plus a row in `notifications`, which is enough to prove the
    event-to-notification wiring works end to end. Swapping in SES/Twilio
    later is an implementation detail of `_send`, not a change to this
    class's interface.
    """

    def __init__(self, repo_factory) -> None:
        self._repo_factory = repo_factory

    async def handle_event(self, event: dict[str, Any]) -> None:
        value = event["value"]
        status = value["status"]
        template = MESSAGES.get(status)
        if template is None:
            return

        message = template.format(amount=Decimal(value["amount"]))
        with self._repo_factory() as session:
            repo = NotificationRepository(session)
            repo.create(
                payment_id=UUID(value["payment_id"]),
                customer_id=value["customer_id"],
                channel="email",
                message=message,
            )
        self._send(value["customer_id"], message)

    @staticmethod
    def _send(customer_id: str, message: str) -> None:
        logger.info("notification -> customer=%s: %s", customer_id, message)
