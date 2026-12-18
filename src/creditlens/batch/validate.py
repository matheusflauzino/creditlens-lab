"""Validação de uma linha da carteira antes do recálculo.

Reaplica as regras de specs/001-api-scoring-credito/data-model.md, que continua sendo a fonte.
O banco só garante "não negativo"; faixas e regras cruzadas ainda podem falhar em linhas reais.
Função pura, só biblioteca padrão.
"""

from decimal import Decimal

from creditlens.scoring.types import ProposalData

_MAX_MONEY = Decimal(10) ** 12  # até 12 dígitos inteiros (data-model.md da etapa 1)
_LATE_DELAY_FLOOR = 30


def _range(name: str, value: int, low: int, high: int) -> str | None:
    if low <= value <= high:
        return None
    return f"{name} fora da faixa ({low} a {high})"


def validate_row(data: ProposalData) -> str | None:
    """Devolve o motivo da rejeição (violações separadas por `; `) ou None se a linha é válida."""
    problems: list[str | None] = []

    if data.monthly_income <= 0:
        problems.append("monthly_income deve ser maior que 0")
    elif data.monthly_income >= _MAX_MONEY:
        problems.append("monthly_income acima do limite de 12 dígitos inteiros")
    for name, value in (
        ("total_debt", data.total_debt),
        ("monthly_debt_payment", data.monthly_debt_payment),
    ):
        if value < 0:
            problems.append(f"{name} não pode ser negativo")
        elif value >= _MAX_MONEY:
            problems.append(f"{name} acima do limite de 12 dígitos inteiros")

    problems.append(_range("credit_history_months", data.credit_history_months, 0, 960))
    problems.append(_range("late_payments_24m", data.late_payments_24m, 0, 999))
    problems.append(_range("worst_delay_days_24m", data.worst_delay_days_24m, 0, 730))
    problems.append(_range("past_defaults", data.past_defaults, 0, 999))

    if data.monthly_debt_payment > 0 and data.total_debt == 0:
        problems.append("monthly_debt_payment só pode ser maior que 0 se total_debt também for")
    if data.late_payments_24m == 0 and data.worst_delay_days_24m > 0:
        problems.append("worst_delay_days_24m deve ser 0 quando late_payments_24m é 0")
    if data.late_payments_24m > 0 and data.worst_delay_days_24m <= _LATE_DELAY_FLOOR:
        problems.append("worst_delay_days_24m deve ser maior que 30 quando há atrasos")

    found = [p for p in problems if p]
    return "; ".join(found) if found else None
