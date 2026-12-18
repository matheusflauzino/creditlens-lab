from dataclasses import replace
from decimal import Decimal

from creditlens.scoring.factors import select_factors
from creditlens.scoring.model import compute
from creditlens.scoring.types import ProposalData


def _codes(data: ProposalData) -> list[str]:
    return [f.code for f in select_factors(compute(data))]


def test_example_factors_in_order(example: ProposalData) -> None:
    assert _codes(example) == ["LATE_PAYMENTS", "COMMITMENT", "SHORT_HISTORY"]


def test_no_reducing_factors_gives_empty_list(pristine: ProposalData) -> None:
    assert select_factors(compute(pristine)) == ()


def test_open_default_comes_first(example: ProposalData) -> None:
    codes = _codes(replace(example, has_open_default=True))
    assert codes == ["OPEN_DEFAULT", "LATE_PAYMENTS", "COMMITMENT"]


def test_caps_come_first_and_list_is_limited_to_three(example: ProposalData) -> None:
    data = replace(
        example,
        has_open_default=True,
        monthly_income=Decimal("1000.00"),
        monthly_debt_payment=Decimal("1500.00"),
    )
    codes = _codes(data)
    assert codes[:2] == ["OPEN_DEFAULT", "PAYMENT_EXCEEDS_INCOME"]
    assert len(codes) == 3


def test_ties_follow_table_order(pristine: ProposalData) -> None:
    data = replace(pristine, credit_history_months=24, late_payments_24m=1, worst_delay_days_24m=31)
    assert _codes(data) == ["SHORT_HISTORY", "LATE_PAYMENTS", "WORST_DELAY"]


def test_every_factor_has_a_description(example: ProposalData) -> None:
    assert all(f.description for f in select_factors(compute(example)))
