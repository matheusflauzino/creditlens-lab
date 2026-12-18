import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest

from creditlens.config import Settings
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

SQL = Path("sql/analytics")
INDEX = "portfolio_band_loss_idx"


def _query(dsn: str, name: str) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as conn:
        return conn.execute((SQL / name).read_text().encode()).fetchall()


def _script(dsn: str, *args: str) -> str:
    env = {**os.environ, "POSTGRES_DSN": dsn}
    done = subprocess.run(
        [sys.executable, "scripts/explain_portfolio.py", *args],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def test_baseline_and_optimized_return_the_same_rows_with_and_without_the_index(
    settings: Settings,
) -> None:
    load_portfolio(settings.postgres_dsn, customers=5000, seed=81)
    _script(settings.postgres_dsn, "--drop-index")
    baseline = _query(settings.postgres_dsn, "top_expected_loss_baseline.sql")
    assert len(baseline) == 50 and {row[0] for row in baseline} == {"A", "B", "C", "D", "E"}
    assert _query(settings.postgres_dsn, "top_expected_loss_optimized.sql") == baseline
    _script(settings.postgres_dsn, "--create-index")
    assert _query(settings.postgres_dsn, "top_expected_loss_optimized.sql") == baseline
    assert _query(settings.postgres_dsn, "top_expected_loss_baseline.sql") == baseline
    # a ordem por faixa é decrescente em perda esperada
    for band in "ABCDE":
        losses = [row[3] for row in baseline if row[0] == band]
        assert losses == sorted(losses, reverse=True)


def test_cumulative_exposure_ends_at_the_portfolio_total(settings: Settings) -> None:
    load_portfolio(settings.postgres_dsn, customers=2000, seed=82)
    rows = _query(settings.postgres_dsn, "cumulative_exposure.sql")
    with psycopg.connect(settings.postgres_dsn) as conn:
        total = conn.execute("SELECT SUM(total_debt) FROM portfolio").fetchone()
    assert total is not None
    assert rows[-1][3] == total[0] and rows[-1][4] == Decimal("100.00")
    cumulative = [row[3] for row in rows]
    assert cumulative == sorted(cumulative)
    assert sum(row[1] for row in rows) == 2000


def test_script_is_idempotent_and_the_optimized_plan_uses_the_index(settings: Settings) -> None:
    load_portfolio(settings.postgres_dsn, customers=5000, seed=83)
    _script(settings.postgres_dsn, "--drop-index")
    _script(settings.postgres_dsn, "--drop-index")  # sem índice: não é erro
    without = _script(settings.postgres_dsn)
    assert f"using {INDEX}" not in without and "Seq Scan" in without
    assert "Execution Time" in without
    _script(settings.postgres_dsn, "--create-index")
    created = _script(settings.postgres_dsn, "--create-index")  # repetir não é erro
    assert f"using {INDEX}" in created and "Execution Time" in created
