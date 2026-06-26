import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from pulsepay.storage.orm import AuditLog, Notification, Payment

GENESIS_HASH = "0" * 64


class PaymentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, customer_id: str, merchant_id: str, amount, currency: str) -> Payment:
        payment = Payment(
            customer_id=customer_id, merchant_id=merchant_id, amount=amount, currency=currency
        )
        self.session.add(payment)
        self.session.commit()
        self.session.refresh(payment)
        return payment

    def get(self, payment_id: uuid.UUID) -> Payment | None:
        return self.session.get(Payment, payment_id)

    def update_status(self, payment_id: uuid.UUID, status: str, risk_score: float | None = None) -> Payment:
        payment = self.session.get(Payment, payment_id)
        if payment is None:
            raise ValueError(f"unknown payment {payment_id}")
        payment.status = status
        if risk_score is not None:
            payment.risk_score = risk_score
        self.session.commit()
        self.session.refresh(payment)
        return payment


class NotificationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, payment_id: uuid.UUID, customer_id: str, channel: str, message: str) -> Notification:
        notification = Notification(
            payment_id=payment_id, customer_id=customer_id, channel=channel, message=message
        )
        self.session.add(notification)
        self.session.commit()
        self.session.refresh(notification)
        return notification


class AuditRepository:
    """Writes hash-chained audit rows. `_last_hash` finds the most recent
    row for *any* payment, since the chain is global -- it's a single
    append-only ledger, not one chain per payment, which means deleting a
    row for payment A still breaks the verifiable history of every
    payment recorded after it, not just A's.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def _last_hash(self) -> str:
        stmt = select(AuditLog.hash).order_by(AuditLog.recorded_at.desc()).limit(1)
        result = self.session.execute(stmt).scalar_one_or_none()
        return result or GENESIS_HASH

    def record(self, *, payment_id: uuid.UUID, event_type: str, payload: dict) -> AuditLog:
        prev_hash = self._last_hash()
        digest_input = json.dumps(
            {"payment_id": str(payment_id), "event_type": event_type, "payload": payload, "prev_hash": prev_hash},
            sort_keys=True,
            default=str,
        )
        row_hash = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()
        entry = AuditLog(
            payment_id=payment_id,
            event_type=event_type,
            payload=payload,
            prev_hash=prev_hash,
            hash=row_hash,
        )
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return entry

    def verify_chain(self) -> bool:
        rows = self.session.execute(select(AuditLog).order_by(AuditLog.recorded_at)).scalars().all()
        expected_prev = GENESIS_HASH
        for row in rows:
            if row.prev_hash != expected_prev:
                return False
            digest_input = json.dumps(
                {
                    "payment_id": str(row.payment_id),
                    "event_type": row.event_type,
                    "payload": row.payload,
                    "prev_hash": row.prev_hash,
                },
                sort_keys=True,
                default=str,
            )
            if hashlib.sha256(digest_input.encode("utf-8")).hexdigest() != row.hash:
                return False
            expected_prev = row.hash
        return True
