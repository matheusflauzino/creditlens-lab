from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from creditlens.api.schemas import Proposal
from creditlens.batch.validate import validate_row
from creditlens.scoring.types import ProposalData
from creditlens.synthetic.generator import generate_proposals, to_payload

VALID = ProposalData(
    monthly_income=Decimal("3000.00"),
    total_debt=Decimal("40000.00"),
    monthly_debt_payment=Decimal("1500.00"),
    credit_history_months=24,
    late_payments_24m=2,
    worst_delay_days_24m=45,
    past_defaults=0,
    has_open_default=False,
)

CASES: list[tuple[str, dict[str, object], str]] = [
    ("income zero", {"monthly_income": Decimal("0")}, "monthly_income deve ser maior que 0"),
    ("income negative", {"monthly_income": Decimal("-1")}, "monthly_income deve ser maior que 0"),
    ("debt negative", {"total_debt": Decimal("-0.01")}, "total_debt não pode ser negativo"),
    (
        "payment negative",
        {"monthly_debt_payment": Decimal("-5")},
        "monthly_debt_payment não pode ser negativo",
    ),
    (
        "history high",
        {"credit_history_months": 961},
        "credit_history_months fora da faixa (0 a 960)",
    ),
    ("history low", {"credit_history_months": -1}, "credit_history_months fora da faixa (0 a 960)"),
    ("late high", {"late_payments_24m": 1000}, "late_payments_24m fora da faixa (0 a 999)"),
    (
        "delay high",
        {"worst_delay_days_24m": 731},
        "worst_delay_days_24m fora da faixa (0 a 730)",
    ),
    ("defaults high", {"past_defaults": 1000}, "past_defaults fora da faixa (0 a 999)"),
    (
        "payment without debt",
        {"total_debt": Decimal("0")},
        "monthly_debt_payment só pode ser maior que 0 se total_debt também for",
    ),
    (
        "delay without late",
        {"late_payments_24m": 0},
        "worst_delay_days_24m deve ser 0 quando late_payments_24m é 0",
    ),
    (
        "late with short delay",
        {"worst_delay_days_24m": 30},
        "worst_delay_days_24m deve ser maior que 30 quando há atrasos",
    ),
]


def test_a_valid_row_passes() -> None:
    assert validate_row(VALID) is None


@pytest.mark.parametrize(("name", "changes", "reason"), CASES, ids=[c[0] for c in CASES])
def test_each_rule_gives_its_reason(name: str, changes: dict[str, object], reason: str) -> None:
    assert validate_row(replace(VALID, **changes)) == reason  # type: ignore[arg-type]


def test_several_violations_become_one_message() -> None:
    row = replace(VALID, monthly_income=Decimal("0"), credit_history_months=2000)
    assert validate_row(row) == (
        "monthly_income deve ser maior que 0; credit_history_months fora da faixa (0 a 960)"
    )


def test_boundaries_are_accepted() -> None:
    row = replace(
        VALID,
        monthly_income=Decimal("0.01"),
        total_debt=Decimal("0"),
        monthly_debt_payment=Decimal("0"),
        credit_history_months=960,
        late_payments_24m=999,
        worst_delay_days_24m=730,
        past_defaults=999,
    )
    assert validate_row(row) is None


def _api_accepts(data: ProposalData) -> bool:
    try:
        Proposal.model_validate(to_payload(data))
    except ValidationError:
        return False
    return True


def test_verdict_matches_the_api_on_synthetic_and_tampered_proposals() -> None:
    proposals = list(generate_proposals(300, seed=7))
    tampered = [replace(p, **changes) for p in proposals[:25] for _, changes, _ in CASES]  # type: ignore[arg-type]
    for data in [*proposals, *tampered]:
        assert (validate_row(data) is None) == _api_accepts(data), data
