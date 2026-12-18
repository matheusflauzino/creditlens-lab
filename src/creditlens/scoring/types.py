"""Tipos puros do cálculo de score (somente biblioteca padrão)."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

MODEL_VERSION = "scorecard-1.0.0"


class Band(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"


@dataclass(frozen=True, slots=True)
class ProposalData:
    """Dados financeiros de uma proposta, já validados."""

    monthly_income: Decimal
    total_debt: Decimal
    monthly_debt_payment: Decimal
    credit_history_months: int
    late_payments_24m: int
    worst_delay_days_24m: int
    past_defaults: int
    has_open_default: bool


@dataclass(frozen=True, slots=True)
class Factor:
    code: str
    description: str


@dataclass(frozen=True, slots=True)
class ScoreResult:
    score: int
    band: Band
    pd_12m: Decimal
    factors: tuple[Factor, ...]
    model_version: str
    input_hash: str
