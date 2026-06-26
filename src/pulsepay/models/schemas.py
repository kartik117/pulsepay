from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    FLAGGED = "flagged"
    PENDING_MANUAL_REVIEW = "pending_manual_review"
    REJECTED = "rejected"


class PaymentRequest(BaseModel):
    customer_id: str
    amount: Decimal = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3, default="USD")
    merchant_id: str


class PaymentRecord(BaseModel):
    id: UUID
    customer_id: str
    merchant_id: str
    amount: Decimal
    currency: str
    status: PaymentStatus
    risk_score: float | None = None
    created_at: datetime


class FraudCheckRequest(BaseModel):
    payment_id: UUID
    customer_id: str
    amount: Decimal


class FraudCheckResult(BaseModel):
    payment_id: UUID
    risk_score: float = Field(ge=0, le=1)
    flagged: bool
    reasons: list[str] = Field(default_factory=list)


class NotificationRecord(BaseModel):
    payment_id: UUID
    customer_id: str
    channel: str
    message: str
    sent_at: datetime


class AuditRecord(BaseModel):
    payment_id: UUID
    event_type: str
    payload: dict
    prev_hash: str
    hash: str
    recorded_at: datetime
