from decimal import Decimal

import pytest

from creditlens.scoring.types import ProposalData


@pytest.fixture
def example() -> ProposalData:
    """Exemplo do quickstart.md: score 632, faixa C, PD 0.0895."""
    return ProposalData(
        monthly_income=Decimal("3000.00"),
        total_debt=Decimal("40000.00"),
        monthly_debt_payment=Decimal("1500.00"),
        credit_history_months=24,
        late_payments_24m=2,
        worst_delay_days_24m=45,
        past_defaults=0,
        has_open_default=False,
    )


@pytest.fixture
def pristine() -> ProposalData:
    return ProposalData(
        monthly_income=Decimal("8000.00"),
        total_debt=Decimal("15000.00"),
        monthly_debt_payment=Decimal("1200.00"),
        credit_history_months=72,
        late_payments_24m=0,
        worst_delay_days_24m=0,
        past_defaults=0,
        has_open_default=False,
    )
