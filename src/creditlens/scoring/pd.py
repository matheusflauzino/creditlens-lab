"""Conversão de score em PD de 12 meses: 1 / (1 + exp((score - 400) / 100))."""

from decimal import ROUND_HALF_UP, Decimal, localcontext

_PLACES = Decimal("0.0001")


def pd_from_score(score: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 28
        exponent = Decimal(score - 400) / Decimal(100)
        value = Decimal(1) / (Decimal(1) + exponent.exp())
        return value.quantize(_PLACES, rounding=ROUND_HALF_UP)
