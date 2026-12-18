"""SC-002 e SC-004 com propostas sintéticas de semente fixa."""

from dataclasses import replace
from decimal import Decimal

from creditlens.scoring.evaluate import evaluate
from creditlens.synthetic.generator import generate_proposals

SEED = 20261217
COUNT = 1000


def test_generator_is_deterministic() -> None:
    assert list(generate_proposals(50, SEED)) == list(generate_proposals(50, SEED))


def test_reevaluation_is_identical() -> None:
    for data in generate_proposals(COUNT, SEED):
        assert evaluate(data) == evaluate(data)


def test_worse_inputs_never_raise_the_score() -> None:
    for data in generate_proposals(COUNT, SEED):
        base = evaluate(data).score
        payment = data.monthly_debt_payment + Decimal("100.00")
        worse = [
            replace(data, total_debt=data.total_debt + Decimal("1000.00")),
            replace(
                data,
                monthly_debt_payment=payment,
                total_debt=max(data.total_debt, payment),
            ),
            replace(
                data,
                late_payments_24m=data.late_payments_24m + 1,
                worst_delay_days_24m=max(data.worst_delay_days_24m, 31),
            ),
            replace(data, worst_delay_days_24m=data.worst_delay_days_24m + 30),
            replace(data, past_defaults=data.past_defaults + 1),
            replace(data, has_open_default=True),
        ]
        better = [
            replace(data, monthly_income=data.monthly_income + Decimal("500.00")),
            replace(data, credit_history_months=data.credit_history_months + 12),
        ]
        assert all(evaluate(w).score <= base for w in worse)
        assert all(evaluate(b).score >= base for b in better)
