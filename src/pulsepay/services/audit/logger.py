from __future__ import annotations

from typing import Any
from uuid import UUID

from pulsepay.storage.repository import AuditRepository


class AuditLogger:
    """Subscribes to every payment topic and writes one hash-chained row
    per event. This is the one service allowed to see all three topics --
    everyone else only needs the slice relevant to their job, but a
    trustworthy audit trail has to see everything to be worth anything.
    """

    def __init__(self, repo_factory) -> None:
        self._repo_factory = repo_factory

    async def handle_event(self, event: dict[str, Any]) -> None:
        value = event["value"]
        with self._repo_factory() as session:
            repo = AuditRepository(session)
            repo.record(
                payment_id=UUID(value["payment_id"]),
                event_type=event["topic"],
                payload=value,
            )
