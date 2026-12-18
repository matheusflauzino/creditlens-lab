"""Registros imutáveis gravados e consultados (ver data-model.md)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from creditlens.scoring.types import Band, Factor, ProposalData


@dataclass(frozen=True, slots=True)
class ProposalRecord:
    proposal_id: UUID
    customer_id: str
    requester: str
    received_at: datetime
    input_hash: str
    data: ProposalData


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    decision_id: UUID
    proposal_id: UUID
    customer_id: str
    requester: str
    evaluated_at: datetime
    model_version: str
    input_hash: str
    score: int
    band: Band
    pd_12m: Decimal
    factors: tuple[Factor, ...]


@dataclass(frozen=True, slots=True)
class PortfolioPosition:
    """Posição atual de um cliente: dados da proposta mais recente e da decisão mais recente."""

    customer_id: str
    proposal_id: UUID
    decision_id: UUID
    decided_at: datetime
    model_version: str
    score: int
    band: Band
    pd_12m: Decimal
    input_hash: str
    data: ProposalData
