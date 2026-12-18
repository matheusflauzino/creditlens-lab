"""Schemas de entrada e saída da API."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
)

from creditlens.records import DecisionRecord, PortfolioPosition, ProposalRecord
from creditlens.scoring.types import Band, ProposalData

DISCLAIMER = (
    "Resultado ilustrativo, calculado com dados fictícios; não serve para decisão real de crédito."
)

CUSTOMER_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

_MONEY_TEXT = re.compile(r"[0-9]{1,12}(\.[0-9]{1,2})?")


def _money_from_text(value: object) -> object:
    """Dinheiro só entra como texto decimal (ver research.md); número JSON vira float."""
    if not isinstance(value, str) or _MONEY_TEXT.fullmatch(value) is None:
        raise ValueError('deve ser texto decimal não negativo com até 2 casas, como "5000.00"')
    return value


Money = Annotated[Decimal, BeforeValidator(_money_from_text)]


class Proposal(BaseModel):
    """Campos na ordem de data-model.md: as validações cruzadas dependem dessa ordem."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    requester: str = Field(min_length=1, max_length=100)
    customer_id: str = Field(pattern=CUSTOMER_ID_PATTERN)
    monthly_income: Money = Field(gt=0)
    total_debt: Money = Field(ge=0)
    monthly_debt_payment: Money = Field(ge=0)
    credit_history_months: int = Field(strict=True, ge=0, le=960)
    late_payments_24m: int = Field(strict=True, ge=0, le=999)
    worst_delay_days_24m: int = Field(strict=True, ge=0, le=730)
    past_defaults: int = Field(strict=True, ge=0, le=999)
    has_open_default: bool = Field(strict=True)

    @field_validator("monthly_debt_payment")
    @classmethod
    def _payment_requires_debt(cls, value: Decimal, info: ValidationInfo) -> Decimal:
        total_debt = info.data.get("total_debt")
        if value > 0 and total_debt is not None and total_debt == 0:
            raise ValueError("só pode ser maior que 0 se total_debt também for")
        return value

    @field_validator("worst_delay_days_24m")
    @classmethod
    def _delay_matches_late_payments(cls, value: int, info: ValidationInfo) -> int:
        late = info.data.get("late_payments_24m")
        if late == 0 and value > 0:
            raise ValueError("deve ser 0 quando late_payments_24m é 0")
        if late is not None and late > 0 and value <= 30:
            raise ValueError("deve ser maior que 30 quando há atrasos acima de 30 dias")
        return value

    def to_data(self) -> ProposalData:
        return ProposalData(
            monthly_income=self.monthly_income,
            total_debt=self.total_debt,
            monthly_debt_payment=self.monthly_debt_payment,
            credit_history_months=self.credit_history_months,
            late_payments_24m=self.late_payments_24m,
            worst_delay_days_24m=self.worst_delay_days_24m,
            past_defaults=self.past_defaults,
            has_open_default=self.has_open_default,
        )


class FactorOut(BaseModel):
    code: str
    description: str


class Decision(BaseModel):
    decision_id: UUID
    proposal_id: UUID
    customer_id: str
    requester: str
    evaluated_at: datetime
    model_version: str
    factors: list[FactorOut] = Field(max_length=3)
    score: int = Field(ge=0, le=1000)
    band: Band
    pd_12m: str
    input_hash: str
    disclaimer: str

    @classmethod
    def from_record(cls, record: DecisionRecord) -> "Decision":
        return cls(
            decision_id=record.decision_id,
            proposal_id=record.proposal_id,
            customer_id=record.customer_id,
            requester=record.requester,
            evaluated_at=record.evaluated_at,
            model_version=record.model_version,
            factors=[FactorOut(code=f.code, description=f.description) for f in record.factors],
            score=record.score,
            band=record.band,
            pd_12m=format(record.pd_12m, "f"),
            input_hash=record.input_hash,
            disclaimer=DISCLAIMER,
        )


def _money_text(value: Decimal) -> str:
    return format(value, "f")


class ProposalOut(BaseModel):
    """A proposta registrada, como consultada (esquema `ProposalData` do contrato)."""

    proposal_id: UUID
    customer_id: str
    requester: str
    received_at: datetime
    input_hash: str
    monthly_income: str
    total_debt: str
    monthly_debt_payment: str
    credit_history_months: int
    late_payments_24m: int
    worst_delay_days_24m: int
    past_defaults: int
    has_open_default: bool

    @classmethod
    def from_record(cls, record: ProposalRecord) -> "ProposalOut":
        data = record.data
        return cls(
            proposal_id=record.proposal_id,
            customer_id=record.customer_id,
            requester=record.requester,
            received_at=record.received_at,
            input_hash=record.input_hash,
            monthly_income=_money_text(data.monthly_income),
            total_debt=_money_text(data.total_debt),
            monthly_debt_payment=_money_text(data.monthly_debt_payment),
            credit_history_months=data.credit_history_months,
            late_payments_24m=data.late_payments_24m,
            worst_delay_days_24m=data.worst_delay_days_24m,
            past_defaults=data.past_defaults,
            has_open_default=data.has_open_default,
        )


class DecisionDetail(BaseModel):
    decision: Decision
    proposal: ProposalOut


class ProposalHistory(BaseModel):
    proposal_id: UUID
    customer_id: str
    decisions: list[Decision]


class PortfolioPositionOut(BaseModel):
    customer_id: str
    proposal_id: UUID
    decision_id: UUID
    decided_at: datetime
    model_version: str
    score: int
    band: Band
    pd_12m: str
    input_hash: str
    monthly_income: str
    total_debt: str
    monthly_debt_payment: str
    credit_history_months: int
    late_payments_24m: int
    worst_delay_days_24m: int
    past_defaults: int
    has_open_default: bool

    @classmethod
    def from_record(cls, record: PortfolioPosition) -> "PortfolioPositionOut":
        data = record.data
        return cls(
            customer_id=record.customer_id,
            proposal_id=record.proposal_id,
            decision_id=record.decision_id,
            decided_at=record.decided_at,
            model_version=record.model_version,
            score=record.score,
            band=record.band,
            pd_12m=_money_text(record.pd_12m),
            input_hash=record.input_hash,
            monthly_income=_money_text(data.monthly_income),
            total_debt=_money_text(data.total_debt),
            monthly_debt_payment=_money_text(data.monthly_debt_payment),
            credit_history_months=data.credit_history_months,
            late_payments_24m=data.late_payments_24m,
            worst_delay_days_24m=data.worst_delay_days_24m,
            past_defaults=data.past_defaults,
            has_open_default=data.has_open_default,
        )


class Reevaluation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    requester: str = Field(min_length=1, max_length=100)
