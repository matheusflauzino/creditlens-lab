"""Construtores de registros para os testes."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from creditlens.records import DecisionRecord, ProposalRecord
from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.types import ProposalData

EXAMPLE = ProposalData(
    monthly_income=Decimal("3000.00"),
    total_debt=Decimal("40000.00"),
    monthly_debt_payment=Decimal("1500.00"),
    credit_history_months=24,
    late_payments_24m=2,
    worst_delay_days_24m=45,
    past_defaults=0,
    has_open_default=False,
)

T0 = datetime(2026, 12, 18, 12, 0, 0, 123000, tzinfo=UTC)


def make_proposal(
    *,
    proposal_id: UUID | None = None,
    customer_id: str = "cli-0001",
    requester: str = "tester",
    received_at: datetime = T0,
    data: ProposalData = EXAMPLE,
) -> ProposalRecord:
    result = evaluate(data)
    return ProposalRecord(
        proposal_id=proposal_id or uuid4(),
        customer_id=customer_id,
        requester=requester,
        received_at=received_at,
        input_hash=result.input_hash,
        data=data,
    )


def make_decision(
    proposal: ProposalRecord,
    *,
    decision_id: UUID | None = None,
    requester: str = "tester",
    evaluated_at: datetime = T0,
) -> DecisionRecord:
    result = evaluate(proposal.data)
    return DecisionRecord(
        decision_id=decision_id or uuid4(),
        proposal_id=proposal.proposal_id,
        customer_id=proposal.customer_id,
        requester=requester,
        evaluated_at=evaluated_at,
        model_version=result.model_version,
        input_hash=result.input_hash,
        score=result.score,
        band=result.band,
        pd_12m=result.pd_12m,
        factors=result.factors,
    )


def with_data(data: ProposalData, **changes: object) -> ProposalData:
    return replace(data, **changes)  # type: ignore[arg-type]  # helper de teste, campos validados em runtime
