"""Rule-based fraud scoring.

Deliberately not ML for v1: with no labeled fraud data for this project,
a trained model would just be overfit noise dressed up as a probability.
Three explainable rules get most of the value a real card network's
fraud rules cover -- amount thresholds and velocity -- and every score
comes with the reasons that produced it, which a black-box model can't
give you for free.
"""

from __future__ import annotations

from decimal import Decimal

HIGH_AMOUNT_THRESHOLD = Decimal("5000")
ELEVATED_AMOUNT_THRESHOLD = Decimal("1000")
VELOCITY_FLAG_COUNT = 3
FLAGGED_RISK_THRESHOLD = 0.5


def score(amount: Decimal, velocity_count: int) -> tuple[float, list[str]]:
    """`velocity_count` is the number of payments seen from this customer
    in the trailing window (see VelocityTracker) -- including this one.
    """
    risk = 0.0
    reasons: list[str] = []

    if amount > HIGH_AMOUNT_THRESHOLD:
        risk += 0.5
        reasons.append(f"amount {amount} exceeds single-transaction threshold of {HIGH_AMOUNT_THRESHOLD}")

    if velocity_count >= VELOCITY_FLAG_COUNT:
        risk += 0.35
        reasons.append(f"{velocity_count} payments from this customer in the last 60s")

    if amount > ELEVATED_AMOUNT_THRESHOLD and velocity_count >= 2:
        risk += 0.15
        reasons.append("elevated amount combined with repeat activity")

    return min(risk, 1.0), reasons


def is_flagged(risk_score: float) -> bool:
    return risk_score >= FLAGGED_RISK_THRESHOLD
