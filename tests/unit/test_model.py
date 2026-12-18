import itertools
from dataclasses import replace
from decimal import Decimal

import pytest

from creditlens.scoring.model import band_for, compute
from creditlens.scoring.pd import pd_from_score
from creditlens.scoring.types import Band, ProposalData


def test_example_penalties_and_score(example: ProposalData) -> None:
    breakdown = compute(example)
    points = {p.code: p.points for p in breakdown.penalties}
    assert points == {
        "COMMITMENT": 113,  # 112.5 arredonda para cima
        "LEVERAGE": 37,
        "SHORT_HISTORY": 60,
        "LATE_PAYMENTS": 120,
        "WORST_DELAY": 38,  # 37.5 arredonda para cima
        "PAST_DEFAULTS": 0,
    }
    assert breakdown.caps == ()
    assert breakdown.score == 632


def test_pristine_profile_scores_1000(pristine: ProposalData) -> None:
    assert compute(pristine).score == 1000


def test_open_default_caps_at_349_even_for_best_profile(pristine: ProposalData) -> None:
    breakdown = compute(replace(pristine, has_open_default=True))
    assert breakdown.score == 349
    assert band_for(breakdown.score) is Band.E
    assert [c.code for c in breakdown.caps] == ["OPEN_DEFAULT"]


def test_payment_above_income_caps_at_499(pristine: ProposalData) -> None:
    data = replace(
        pristine,
        monthly_income=Decimal("1000.00"),
        monthly_debt_payment=Decimal("1500.00"),
        total_debt=Decimal("5000.00"),
        credit_history_months=120,
    )
    breakdown = compute(data)
    assert breakdown.score == 499
    assert band_for(breakdown.score) is Band.D
    assert [c.code for c in breakdown.caps] == ["PAYMENT_EXCEEDS_INCOME"]


def test_payment_equal_to_income_is_not_capped(pristine: ProposalData) -> None:
    data = replace(
        pristine,
        monthly_income=Decimal("1000.00"),
        monthly_debt_payment=Decimal("1000.00"),
        total_debt=Decimal("5000.00"),
        credit_history_months=120,
    )
    breakdown = compute(data)
    assert breakdown.caps == ()
    assert breakdown.score == 700


def test_penalties_respect_ceilings(pristine: ProposalData) -> None:
    data = replace(
        pristine,
        late_payments_24m=999,
        worst_delay_days_24m=730,
        past_defaults=999,
        monthly_income=Decimal("1000.00"),
        monthly_debt_payment=Decimal("9000.00"),
        total_debt=Decimal("900000.00"),
        credit_history_months=0,
    )
    points = {p.code: p.points for p in compute(data).penalties}
    assert points == {
        "COMMITMENT": 300,
        "LEVERAGE": 150,
        "SHORT_HISTORY": 100,
        "LATE_PAYMENTS": 200,
        "WORST_DELAY": 150,
        "PAST_DEFAULTS": 200,
    }
    assert compute(data).score == 0


@pytest.mark.parametrize(
    ("score", "band"),
    [
        (1000, Band.A),
        (800, Band.A),
        (799, Band.B),
        (650, Band.B),
        (649, Band.C),
        (500, Band.C),
        (499, Band.D),
        (350, Band.D),
        (349, Band.E),
        (0, Band.E),
    ],
)
def test_band_boundaries(score: int, band: Band) -> None:
    assert band_for(score) is band


def test_pd_known_values() -> None:
    assert pd_from_score(632) == Decimal("0.0895")
    assert pd_from_score(0) == Decimal("0.9820")
    assert pd_from_score(1000) == Decimal("0.0025")


def test_pd_never_increases_with_score() -> None:
    values = [pd_from_score(s) for s in range(1001)]
    assert all(0 <= v <= 1 for v in values)
    assert all(a >= b for a, b in itertools.pairwise(values))
