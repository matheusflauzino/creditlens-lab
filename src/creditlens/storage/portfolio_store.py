"""Carteira de clientes no Postgres: uma linha por cliente, com a posição mais recente."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC
from decimal import Decimal
from typing import Any

import psycopg
from psycopg_pool import ConnectionPool

from creditlens.config import Settings
from creditlens.records import DecisionRecord, PortfolioPosition, ProposalRecord
from creditlens.scoring.types import Band, ProposalData
from creditlens.storage.errors import StorageUnavailable

SCHEMA = """
CREATE TABLE IF NOT EXISTS portfolio (
    customer_id           text PRIMARY KEY CHECK (customer_id ~ '^[A-Za-z0-9_-]{1,64}$'),
    proposal_id           uuid NOT NULL,
    decision_id           uuid NOT NULL,
    decided_at            timestamptz NOT NULL,
    model_version         text NOT NULL,
    score                 integer NOT NULL CHECK (score BETWEEN 0 AND 1000),
    band                  char(1) NOT NULL CHECK (band IN ('A', 'B', 'C', 'D', 'E')),
    pd_12m                numeric(5, 4) NOT NULL CHECK (pd_12m BETWEEN 0 AND 1),
    monthly_income        numeric(14, 2) NOT NULL CHECK (monthly_income > 0),
    total_debt            numeric(14, 2) NOT NULL CHECK (total_debt >= 0),
    monthly_debt_payment  numeric(14, 2) NOT NULL CHECK (monthly_debt_payment >= 0),
    credit_history_months integer NOT NULL CHECK (credit_history_months >= 0),
    late_payments_24m     integer NOT NULL CHECK (late_payments_24m >= 0),
    worst_delay_days_24m  integer NOT NULL CHECK (worst_delay_days_24m >= 0),
    past_defaults         integer NOT NULL CHECK (past_defaults >= 0),
    has_open_default      boolean NOT NULL,
    input_hash            char(64) NOT NULL
);
CREATE INDEX IF NOT EXISTS portfolio_band_idx ON portfolio (band);
"""

COLUMNS = (
    "customer_id, proposal_id, decision_id, decided_at, model_version, score, band, pd_12m, "
    "monthly_income, total_debt, monthly_debt_payment, credit_history_months, late_payments_24m, "
    "worst_delay_days_24m, past_defaults, has_open_default, input_hash"
)

# Só troca a linha quando a decisão nova é mais recente; o desempate é pelo decision_id.
UPSERT = f"""
INSERT INTO portfolio ({COLUMNS})
VALUES (%(customer_id)s, %(proposal_id)s, %(decision_id)s, %(decided_at)s, %(model_version)s,
        %(score)s, %(band)s, %(pd_12m)s, %(monthly_income)s, %(total_debt)s,
        %(monthly_debt_payment)s, %(credit_history_months)s, %(late_payments_24m)s,
        %(worst_delay_days_24m)s, %(past_defaults)s, %(has_open_default)s, %(input_hash)s)
ON CONFLICT (customer_id) DO UPDATE SET
    proposal_id = EXCLUDED.proposal_id,
    decision_id = EXCLUDED.decision_id,
    decided_at = EXCLUDED.decided_at,
    model_version = EXCLUDED.model_version,
    score = EXCLUDED.score,
    band = EXCLUDED.band,
    pd_12m = EXCLUDED.pd_12m,
    monthly_income = EXCLUDED.monthly_income,
    total_debt = EXCLUDED.total_debt,
    monthly_debt_payment = EXCLUDED.monthly_debt_payment,
    credit_history_months = EXCLUDED.credit_history_months,
    late_payments_24m = EXCLUDED.late_payments_24m,
    worst_delay_days_24m = EXCLUDED.worst_delay_days_24m,
    past_defaults = EXCLUDED.past_defaults,
    has_open_default = EXCLUDED.has_open_default,
    input_hash = EXCLUDED.input_hash
WHERE (portfolio.decided_at, portfolio.decision_id) < (EXCLUDED.decided_at, EXCLUDED.decision_id)
"""

Row = tuple[Any, ...]


@contextmanager
def _guard() -> Iterator[None]:
    """Falha do driver ou do pool (inclusive tempo esgotado) vira StorageUnavailable."""
    try:
        yield
    except psycopg.Error as exc:
        raise StorageUnavailable(f"Postgres: {exc}") from exc


def _row_to_position(row: Row) -> PortfolioPosition:
    return PortfolioPosition(
        customer_id=row[0],
        proposal_id=row[1],
        decision_id=row[2],
        decided_at=row[3].astimezone(UTC),
        model_version=row[4],
        score=row[5],
        band=Band(row[6]),
        pd_12m=row[7],
        input_hash=row[16],
        data=ProposalData(
            monthly_income=_money(row[8]),
            total_debt=_money(row[9]),
            monthly_debt_payment=_money(row[10]),
            credit_history_months=row[11],
            late_payments_24m=row[12],
            worst_delay_days_24m=row[13],
            past_defaults=row[14],
            has_open_default=row[15],
        ),
    )


def _money(value: Decimal) -> Decimal:
    return value


class PortfolioStore:
    def __init__(self, dsn: str, timeout: float = 2.0) -> None:
        # open=False: o pool só abre em open(); assim criar o objeto nunca toca o banco.
        self._pool: ConnectionPool[psycopg.Connection[Row]] = ConnectionPool(
            dsn, min_size=1, max_size=5, timeout=timeout, open=False
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "PortfolioStore":
        return cls(settings.postgres_dsn, settings.mongo_timeout_ms / 1000)

    def open(self) -> None:
        self._pool.open()

    def close(self) -> None:
        self._pool.close()

    def ensure_schema(self) -> None:
        with _guard(), self._pool.connection() as conn:
            conn.execute(SCHEMA.encode())

    def apply(self, decision: DecisionRecord, proposal: ProposalRecord) -> bool:
        """Aplica a decisão à carteira. Devolve False quando a linha atual já é mais recente."""
        data = proposal.data
        params = {
            "customer_id": decision.customer_id,
            "proposal_id": decision.proposal_id,
            "decision_id": decision.decision_id,
            "decided_at": decision.evaluated_at,
            "model_version": decision.model_version,
            "score": decision.score,
            "band": decision.band.value,
            "pd_12m": decision.pd_12m,
            "monthly_income": data.monthly_income,
            "total_debt": data.total_debt,
            "monthly_debt_payment": data.monthly_debt_payment,
            "credit_history_months": data.credit_history_months,
            "late_payments_24m": data.late_payments_24m,
            "worst_delay_days_24m": data.worst_delay_days_24m,
            "past_defaults": data.past_defaults,
            "has_open_default": data.has_open_default,
            "input_hash": decision.input_hash,
        }
        with _guard(), self._pool.connection() as conn:
            return conn.execute(UPSERT.encode(), params).rowcount == 1

    def get(self, customer_id: str) -> PortfolioPosition | None:
        query = f"SELECT {COLUMNS} FROM portfolio WHERE customer_id = %s"
        with _guard(), self._pool.connection() as conn:
            row = conn.execute(query.encode(), (customer_id,)).fetchone()
        return None if row is None else _row_to_position(row)

    def iter_all(self) -> Iterator[PortfolioPosition]:
        query = f"SELECT {COLUMNS} FROM portfolio ORDER BY customer_id"
        with _guard(), self._pool.connection() as conn:
            rows = conn.execute(query.encode()).fetchall()
        return iter([_row_to_position(row) for row in rows])
