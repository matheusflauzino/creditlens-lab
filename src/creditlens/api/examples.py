"""Exemplos nomeados do corpo de `POST /v1/evaluations`, exibidos no Swagger (`/docs`).

Todos são fictícios. Os testes garantem que cada exemplo continua dando o resultado descrito.
"""

from typing import Any

_BASE: dict[str, Any] = {
    "requester": "analista.demo",
    "customer_id": "cli-0001",
    "monthly_income": "4800.00",
    "total_debt": "22000.00",
    "monthly_debt_payment": "1100.00",
    "credit_history_months": 48,
    "late_payments_24m": 0,
    "worst_delay_days_24m": 0,
    "past_defaults": 0,
    "has_open_default": False,
}


def _example(summary: str, description: str, **changes: Any) -> dict[str, Any]:
    return {"summary": summary, "description": description, "value": {**_BASE, **changes}}


PROPOSAL_EXAMPLES: dict[str, dict[str, Any]] = {
    "bom_pagador": _example(
        "Bom pagador (faixa A)",
        "Renda alta, dívida baixa, longo histórico e nenhum atraso.",
        monthly_income="12500.00",
        total_debt="18000.00",
        monthly_debt_payment="1450.00",
        credit_history_months=120,
    ),
    "renda_media_com_atrasos": _example(
        "Renda média com atrasos (faixa B)",
        "Dívida moderada, histórico de 2 anos e dois atrasos, o maior de 60 dias.",
        total_debt="30000.00",
        monthly_debt_payment="1900.00",
        credit_history_months=24,
        late_payments_24m=2,
        worst_delay_days_24m=60,
    ),
    "alto_comprometimento": _example(
        "Renda muito comprometida (faixa C)",
        "As parcelas consomem quase 70% da renda e há dois atrasos.",
        monthly_income="3200.00",
        total_debt="38000.00",
        monthly_debt_payment="2200.00",
        credit_history_months=30,
        late_payments_24m=2,
        worst_delay_days_24m=60,
    ),
    "risco_elevado": _example(
        "Risco elevado (faixa D)",
        "Três atrasos, uma inadimplência anterior quitada e 60% da renda em parcelas.",
        monthly_income="3000.00",
        total_debt="45000.00",
        monthly_debt_payment="1800.00",
        credit_history_months=30,
        late_payments_24m=3,
        worst_delay_days_24m=75,
        past_defaults=1,
    ),
    "sem_historico": _example(
        "Cliente novo, sem histórico (faixa A)",
        "Sem dívidas e sem tempo de relacionamento: avaliado, com o fator de histórico curto.",
        monthly_income="3500.00",
        total_debt="0.00",
        monthly_debt_payment="0.00",
        credit_history_months=0,
    ),
    "parcelas_acima_da_renda": _example(
        "Parcelas maiores que a renda (faixa E)",
        "As parcelas passam da renda (teto de 499); com os atrasos, o score cai ainda mais.",
        monthly_income="2500.00",
        total_debt="60000.00",
        monthly_debt_payment="3100.00",
        credit_history_months=18,
        late_payments_24m=3,
        worst_delay_days_24m=90,
        past_defaults=1,
    ),
    "inadimplente_em_aberto": _example(
        "Inadimplência em aberto (faixa E)",
        "Renda boa e dívida baixa, mas há uma inadimplência em aberto: o teto é 349.",
        monthly_income="9000.00",
        total_debt="8000.00",
        monthly_debt_payment="600.00",
        credit_history_months=96,
        has_open_default=True,
    ),
    "proposta_invalida": _example(
        "Proposta inválida (retorna 422)",
        "Renda zero, inadimplências negativas e atraso incoerente: todos os erros vêm juntos.",
        monthly_income="0",
        past_defaults=-1,
        late_payments_24m=0,
        worst_delay_days_24m=40,
    ),
}
