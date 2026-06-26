from uuid import uuid4

import pytest

from pulsepay.services.audit.logger import AuditLogger
from pulsepay.storage.orm import AuditLog
from pulsepay.storage.repository import AuditRepository


@pytest.mark.asyncio
async def test_chain_verifies_after_multiple_events(session_factory):
    audit_logger = AuditLogger(session_factory)
    payment_id = uuid4()

    await audit_logger.handle_event(
        {"topic": "payments.requested", "value": {"payment_id": str(payment_id), "amount": "100"}}
    )
    await audit_logger.handle_event(
        {
            "topic": "payments.processed",
            "value": {"payment_id": str(payment_id), "amount": "100", "status": "processed"},
        }
    )

    with session_factory() as session:
        assert AuditRepository(session).verify_chain() is True


@pytest.mark.asyncio
async def test_each_row_links_to_the_previous_hash(session_factory):
    audit_logger = AuditLogger(session_factory)
    payment_id = uuid4()

    await audit_logger.handle_event(
        {"topic": "payments.requested", "value": {"payment_id": str(payment_id), "amount": "100"}}
    )
    await audit_logger.handle_event(
        {
            "topic": "payments.processed",
            "value": {"payment_id": str(payment_id), "amount": "100", "status": "processed"},
        }
    )

    with session_factory() as session:
        rows = session.query(AuditLog).order_by(AuditLog.recorded_at).all()
        assert rows[1].prev_hash == rows[0].hash


@pytest.mark.asyncio
async def test_tampering_with_a_row_breaks_chain_verification(session_factory):
    audit_logger = AuditLogger(session_factory)
    payment_id = uuid4()

    await audit_logger.handle_event(
        {"topic": "payments.requested", "value": {"payment_id": str(payment_id), "amount": "100"}}
    )

    with session_factory() as session:
        row = session.query(AuditLog).first()
        row.payload = {"tampered": True}
        session.commit()

    with session_factory() as session:
        assert AuditRepository(session).verify_chain() is False
