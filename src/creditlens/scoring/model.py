"""Scorecard `scorecard-1.0.0`: penalidades lineares e tetos (ver data-model.md)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext

from creditlens.scoring.types import Band, ProposalData

BASE_SCORE = 1000
OPEN_DEFAULT_CEILING = 349
PAYMENT_EXCEEDS_INCOME_CEILING = 499

_ZERO = Decimal(0)
_ONE = Decimal(1)


@dataclass(frozen=True, slots=True)
class Penalty:
    code: str
    points: int


@dataclass(frozen=True, slots=True)
class Cap:
    code: str
    ceiling: int


@dataclass(frozen=True, slots=True)
class Breakdown:
    """Resultado do cálculo: penalidades (todas, na ordem da tabela), tetos aplicáveis e score."""

    penalties: tuple[Penalty, ...]
    caps: tuple[Cap, ...]
    score: int


def _clamp(value: Decimal) -> Decimal:
    return max(_ZERO, min(_ONE, value))


def _round(value: Decimal) -> int:
    return int(value.quantize(_ONE, rounding=ROUND_HALF_UP))


def band_for(score: int) -> Band:
    if score >= 800:
        return Band.A
    if score >= 650:
        return Band.B
    if score >= 500:
        return Band.C
    if score >= 350:
        return Band.D
    return Band.E


def compute(data: ProposalData) -> Breakdown:
    if data.monthly_income <= 0:
        raise ValueError("monthly_income deve ser maior que zero")
    with localcontext() as ctx:
        ctx.prec = 28
        ratio = data.monthly_debt_payment / data.monthly_income
        leverage = data.total_debt / (12 * data.monthly_income)
        penalties = (
            Penalty("COMMITMENT", _round(300 * _clamp((ratio - Decimal("0.2")) / Decimal("0.8")))),
            Penalty("LEVERAGE", _round(150 * _clamp((leverage - Decimal("0.5")) / Decimal("2.5")))),
            Penalty(
                "SHORT_HISTORY",
                _round(100 * _clamp(Decimal(60 - data.credit_history_months) / 60)),
            ),
            Penalty("LATE_PAYMENTS", min(data.late_payments_24m * 60, 200)),
            Penalty("WORST_DELAY", _round(150 * _clamp(Decimal(data.worst_delay_days_24m) / 180))),
            Penalty("PAST_DEFAULTS", min(data.past_defaults * 100, 200)),
        )
        exceeds_income = ratio > 1
    caps: list[Cap] = []
    if data.has_open_default:
        caps.append(Cap("OPEN_DEFAULT", OPEN_DEFAULT_CEILING))
    if exceeds_income:
        caps.append(Cap("PAYMENT_EXCEEDS_INCOME", PAYMENT_EXCEEDS_INCOME_CEILING))
    score = max(0, BASE_SCORE - sum(p.points for p in penalties))
    for cap in caps:
        score = min(score, cap.ceiling)
    return Breakdown(penalties=penalties, caps=tuple(caps), score=score)
