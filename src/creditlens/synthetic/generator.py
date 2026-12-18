"""Gerador de propostas sintéticas, determinístico para uma mesma semente."""

import random
from collections.abc import Iterator
from decimal import Decimal

from creditlens.scoring.types import ProposalData


def _money(rng: random.Random, low: int, high: int) -> Decimal:
    return Decimal(rng.randint(low * 100, high * 100)) / Decimal(100)


def generate_proposals(count: int, seed: int) -> Iterator[ProposalData]:
    """Gera `count` propostas válidas segundo data-model.md."""
    rng = random.Random(seed)
    for _ in range(count):
        income = _money(rng, 1_500, 30_000)
        ratio = Decimal(0) if rng.random() < 0.15 else Decimal(rng.random()) * Decimal("1.3")
        payment = (income * ratio).quantize(Decimal("0.01"))
        if payment > 0:
            total_debt = payment * rng.randint(3, 60)
        elif rng.random() < 0.2:
            total_debt = _money(rng, 100, 5_000)
        else:
            total_debt = Decimal(0)
        late = 0 if rng.random() < 0.7 else rng.randint(1, 6)
        yield ProposalData(
            monthly_income=income,
            total_debt=total_debt.quantize(Decimal("0.01")),
            monthly_debt_payment=payment,
            credit_history_months=rng.randint(0, 240),
            late_payments_24m=late,
            worst_delay_days_24m=rng.randint(31, 365) if late else 0,
            past_defaults=0 if rng.random() < 0.8 else rng.randint(1, 3),
            has_open_default=rng.random() < 0.08,
        )


def to_payload(
    data: ProposalData, requester: str = "synthetic", customer_id: str = "cli-synthetic"
) -> dict[str, object]:
    """Converte uma proposta no corpo JSON da API (dinheiro como texto)."""
    return {
        "requester": requester,
        "customer_id": customer_id,
        "monthly_income": f"{data.monthly_income:.2f}",
        "total_debt": f"{data.total_debt:.2f}",
        "monthly_debt_payment": f"{data.monthly_debt_payment:.2f}",
        "credit_history_months": data.credit_history_months,
        "late_payments_24m": data.late_payments_24m,
        "worst_delay_days_24m": data.worst_delay_days_24m,
        "past_defaults": data.past_defaults,
        "has_open_default": data.has_open_default,
    }
