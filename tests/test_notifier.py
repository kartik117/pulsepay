from uuid import uuid4

import pytest

from pulsepay.services.notification.notifier import Notifier
from pulsepay.storage.orm import Notification


@pytest.mark.asyncio
async def test_processed_event_creates_a_notification_row(session_factory):
    notifier = Notifier(session_factory)
    payment_id = uuid4()
    event = {
        "value": {
            "payment_id": str(payment_id),
            "customer_id": "cust-1",
            "amount": "100",
            "status": "processed",
        }
    }

    await notifier.handle_event(event)

    with session_factory() as session:
        rows = session.query(Notification).all()
        assert len(rows) == 1
        assert rows[0].payment_id == payment_id
        assert "processed successfully" in rows[0].message


@pytest.mark.asyncio
async def test_flagged_event_uses_review_message(session_factory):
    notifier = Notifier(session_factory)
    event = {
        "value": {
            "payment_id": str(uuid4()),
            "customer_id": "cust-1",
            "amount": "6000",
            "status": "flagged",
        }
    }

    await notifier.handle_event(event)

    with session_factory() as session:
        rows = session.query(Notification).all()
        assert "requires manual review" in rows[0].message


@pytest.mark.asyncio
async def test_non_terminal_status_is_ignored(session_factory):
    notifier = Notifier(session_factory)
    event = {
        "value": {
            "payment_id": str(uuid4()),
            "customer_id": "cust-1",
            "amount": "100",
            "status": "pending_manual_review",
        }
    }

    await notifier.handle_event(event)

    with session_factory() as session:
        assert session.query(Notification).count() == 0
