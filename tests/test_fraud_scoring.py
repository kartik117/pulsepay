from decimal import Decimal

from pulsepay.services.fraud import scoring


def test_low_amount_low_velocity_is_clear():
    risk, reasons = scoring.score(Decimal("50"), velocity_count=1)
    assert risk == 0.0
    assert reasons == []
    assert not scoring.is_flagged(risk)


def test_high_amount_alone_crosses_flag_threshold():
    risk, reasons = scoring.score(Decimal("6000"), velocity_count=1)
    assert risk == 0.5
    assert "exceeds" in reasons[0]
    assert scoring.is_flagged(risk)


def test_high_velocity_alone_is_not_enough_to_flag():
    risk, reasons = scoring.score(Decimal("50"), velocity_count=3)
    assert risk == 0.35
    assert not scoring.is_flagged(risk)


def test_high_amount_and_velocity_compound():
    risk, reasons = scoring.score(Decimal("6000"), velocity_count=3)
    assert risk == 1.0
    assert len(reasons) == 3
    assert scoring.is_flagged(risk)
