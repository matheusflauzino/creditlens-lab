"""Registros do lote: execução, rejeição e relatório (dataclasses imutáveis)."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

Status = Literal["success", "failure"]


@dataclass(frozen=True, slots=True)
class ExecutionRecord:
    """Uma tentativa do lote; vira `manifest.json` (sucesso) e uma linha de `runs/` (sempre)."""

    execution_id: str
    reference_date: date
    model_version: str
    snapshot_fingerprint: str | None
    status: Status
    started_at: datetime
    finished_at: datetime
    rows_read: int
    rows_written: int
    rows_rejected: int
    divergences: int
    rejections_by_reason: dict[str, int]
    error: str | None


@dataclass(frozen=True, slots=True)
class RejectionRow:
    customer_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class Counts:
    rows_read: int
    rows_written: int
    rows_rejected: int
    divergences: int


@dataclass(frozen=True, slots=True)
class BandLine:
    """Uma faixa (ou o total, com `band=None`). Tudo em decimais exatos."""

    band: str | None
    customers: int
    exposure: Decimal
    avg_pd_12m: Decimal
    expected_default: Decimal


@dataclass(frozen=True, slots=True)
class Migration:
    from_band: str
    to_band: str
    customers: int


@dataclass(frozen=True, slots=True)
class Report:
    execution_id: str
    reference_date: date
    model_version: str
    snapshot_fingerprint: str
    counts: Counts
    bands: tuple[BandLine, ...]
    total: BandLine
    migration: tuple[Migration, ...]
    disclaimer: str
