"""Carga sintética da carteira (Postgres) em volume: python -m creditlens.synthetic.portfolio.

Os dados vêm do gerador de propostas e do `evaluate()`, então cada linha é coerente com a API.
Dados exclusivamente sintéticos.
"""

import argparse
import os
import random
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import psycopg

from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.model import band_for
from creditlens.scoring.pd import pd_from_score
from creditlens.scoring.types import MODEL_VERSION, ProposalData
from creditlens.storage.portfolio_store import PortfolioStore
from creditlens.synthetic.generator import generate_proposals

_BASE_TIME = datetime(2026, 12, 1, tzinfo=UTC)
_COLUMNS = (
    "customer_id, proposal_id, decision_id, decided_at, model_version, score, band, pd_12m, "
    "monthly_income, total_debt, monthly_debt_payment, credit_history_months, late_payments_24m, "
    "worst_delay_days_24m, past_defaults, has_open_default, input_hash"
)


def _break_rules(data: ProposalData, kind: int) -> ProposalData:
    """Viola uma regra cruzada ou de faixa que os CHECK do banco não pegam."""
    if kind == 0:  # pior atraso sem atrasos
        return replace(data, late_payments_24m=0, worst_delay_days_24m=45)
    if kind == 1:  # parcela sem dívida
        return replace(data, total_debt=Decimal("0.00"), monthly_debt_payment=Decimal("100.00"))
    return replace(data, credit_history_months=961)  # histórico acima do limite


def build_rows(
    customers: int,
    seed: int,
    invalid_rate: float = 0.0,
    model_version: str = MODEL_VERSION,
) -> Iterator[tuple[Any, ...]]:
    rng = random.Random(seed)
    invalid_count = round(customers * invalid_rate)
    invalid_at = set(random.Random(seed + 1).sample(range(customers), invalid_count))
    for index, data in enumerate(generate_proposals(customers, seed)):
        if index in invalid_at:
            data = _break_rules(data, index % 3)
        result = evaluate(data)
        score, band, pd = result.score, result.band, result.pd_12m
        if model_version != MODEL_VERSION:
            # versão antiga simulada: o mesmo dado, com um score um pouco diferente
            score = max(0, min(1000, score + rng.randint(-120, 120)))
            band, pd = band_for(score), pd_from_score(score)
        yield (
            f"cli-{index:06d}",
            UUID(int=rng.getrandbits(128), version=4),
            UUID(int=rng.getrandbits(128), version=4),
            _BASE_TIME + timedelta(seconds=index),
            model_version,
            score,
            band.value,
            pd,
            data.monthly_income,
            data.total_debt,
            data.monthly_debt_payment,
            data.credit_history_months,
            data.late_payments_24m,
            data.worst_delay_days_24m,
            data.past_defaults,
            data.has_open_default,
            result.input_hash,
        )


def load_portfolio(
    dsn: str,
    customers: int,
    seed: int = 42,
    invalid_rate: float = 0.0,
    model_version: str = MODEL_VERSION,
    reset: bool = False,
) -> int:
    """Carrega a carteira com COPY e devolve o número de linhas gravadas."""
    store = PortfolioStore(dsn)
    store.open()
    try:
        store.ensure_schema()
    finally:
        store.close()
    with psycopg.connect(dsn) as conn:
        if reset:
            conn.execute("TRUNCATE portfolio")
        with (
            conn.cursor() as cursor,
            cursor.copy(f"COPY portfolio ({_COLUMNS}) FROM STDIN") as copy,
        ):
            for row in build_rows(customers, seed, invalid_rate, model_version):
                copy.write_row(row)
    return customers


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Carga sintética da carteira")
    parser.add_argument("--customers", type=int, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--invalid-rate", type=float, default=0.0)
    parser.add_argument("--model-version", default=MODEL_VERSION)
    parser.add_argument("--reset", action="store_true", help="esvazia a carteira antes")
    args = parser.parse_args(argv)
    dsn = (env if env is not None else os.environ).get("POSTGRES_DSN")
    if not dsn:
        print("variável POSTGRES_DSN ausente (veja .env.example)", file=sys.stderr)
        return 2
    count = load_portfolio(
        dsn, args.customers, args.seed, args.invalid_rate, args.model_version, args.reset
    )
    print(f"{count} clientes sintéticos carregados na carteira")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
