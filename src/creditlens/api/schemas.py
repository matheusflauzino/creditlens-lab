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

from creditlens.scoring.types import Band, ProposalData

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
    requester: str
    evaluated_at: datetime
    model_version: str
    factors: list[FactorOut] = Field(max_length=3)
    score: int = Field(ge=0, le=1000)
    band: Band
    pd_12m: str
    input_hash: str
    disclaimer: str
