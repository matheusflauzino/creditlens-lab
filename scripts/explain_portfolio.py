"""Mede o plano e o tempo da consulta "maiores perdas esperadas por faixa", com e sem índice.

Uso: uv run python scripts/explain_portfolio.py [--create-index | --drop-index]
Lê POSTGRES_DSN. Sem índice usa a consulta de linha de base; com índice, a otimizada.
O índice só é criado e removido por este script, nunca pelo esquema da aplicação.
"""

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

import psycopg

INDEX = "portfolio_band_loss_idx"
SQL_DIR = Path(__file__).resolve().parent.parent / "sql" / "analytics"
RUNS = 5


def index_exists(conn: psycopg.Connection[tuple[object, ...]]) -> bool:
    row = conn.execute("SELECT to_regclass(%s)", (INDEX,)).fetchone()
    return row is not None and row[0] is not None


def create_index(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS {INDEX} "
        "ON portfolio (band, ((pd_12m * total_debt)) DESC, customer_id)"
    )


def drop_index(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    conn.execute(f"DROP INDEX IF EXISTS {INDEX}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--create-index", action="store_true")
    group.add_argument("--drop-index", action="store_true")
    args = parser.parse_args(argv)
    dsn = os.environ.get("POSTGRES_DSN")
    if not dsn:
        print("variável POSTGRES_DSN ausente (veja .env.example)", file=sys.stderr)
        return 2

    with psycopg.connect(dsn, autocommit=True) as conn:
        if args.create_index:
            create_index(conn)
        elif args.drop_index:
            drop_index(conn)
        conn.execute("ANALYZE portfolio")
        indexed = index_exists(conn)
        name = "top_expected_loss_optimized.sql" if indexed else "top_expected_loss_baseline.sql"
        query = (SQL_DIR / name).read_text()
        count = conn.execute("SELECT COUNT(*) FROM portfolio").fetchone()
        print(f"consulta: {name} ({'com' if indexed else 'sem'} índice {INDEX})")
        print(f"linhas na carteira: {count[0] if count else 0}")

        plan = conn.execute(("EXPLAIN (ANALYZE, BUFFERS) " + query.rstrip().rstrip(";")).encode())
        print("\n".join(str(row[0]) for row in plan.fetchall()))

        timings: list[float] = []
        rows = 0
        for _ in range(RUNS):
            start = time.perf_counter()
            rows = len(conn.execute(query.encode()).fetchall())
            timings.append(time.perf_counter() - start)
        print(
            f"\n{RUNS} execuções, {rows} linhas: melhor {min(timings) * 1000:.2f} ms, "
            f"mediana {statistics.median(timings) * 1000:.2f} ms"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
