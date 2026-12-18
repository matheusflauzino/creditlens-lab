"""Seleção dos fatores que mais reduziram o score (ver data-model.md)."""

from creditlens.scoring.model import Breakdown
from creditlens.scoring.types import Factor

MAX_FACTORS = 3

_DESCRIPTIONS = {
    "OPEN_DEFAULT": "Inadimplência em aberto",
    "PAYMENT_EXCEEDS_INCOME": "Parcelas maiores que a renda",
    "COMMITMENT": "Parcelas comprometem muito a renda",
    "LEVERAGE": "Dívida total alta para a renda",
    "SHORT_HISTORY": "Histórico de crédito curto",
    "LATE_PAYMENTS": "Atrasos recentes",
    "WORST_DELAY": "Atraso longo",
    "PAST_DEFAULTS": "Inadimplências anteriores",
}


def select_factors(breakdown: Breakdown) -> tuple[Factor, ...]:
    """Tetos aplicáveis primeiro; depois as penalidades maiores que 0, da maior para a menor.

    O empate entre penalidades segue a ordem da tabela (a ordenação do Python é estável).
    """
    penalties = sorted(
        (p for p in breakdown.penalties if p.points > 0), key=lambda p: p.points, reverse=True
    )
    codes = [c.code for c in breakdown.caps] + [p.code for p in penalties]
    return tuple(Factor(code, _DESCRIPTIONS[code]) for code in codes[:MAX_FACTORS])
