import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import psycopg
import pytest
from psycopg import errors

from creditlens.config import Settings
from creditlens.records import DecisionRecord, ProposalRecord
from creditlens.scoring.types import Band
from creditlens.storage.errors import StorageUnavailable
from creditlens.storage.portfolio_store import PortfolioStore
from tests.factories import EXAMPLE, T0, make_decision, make_proposal, with_data

pytestmark = pytest.mark.integration

# data-model.md, tabela `portfolio`: coluna -> (tipo, precisão/tamanho)
EXPECTED_COLUMNS = {
    "customer_id": ("text", None),
    "proposal_id": ("uuid", None),
    "decision_id": ("uuid", None),
    "decided_at": ("timestamp with time zone", None),
    "model_version": ("text", None),
    "score": ("integer", None),
    "band": ("character", 1),
    "pd_12m": ("numeric", (5, 4)),
    "monthly_income": ("numeric", (14, 2)),
    "total_debt": ("numeric", (14, 2)),
    "monthly_debt_payment": ("numeric", (14, 2)),
    "credit_history_months": ("integer", None),
    "late_payments_24m": ("integer", None),
    "worst_delay_days_24m": ("integer", None),
    "past_defaults": ("integer", None),
    "has_open_default": ("boolean", None),
    "input_hash": ("character", 64),
}


def _conn(settings: Settings) -> psycopg.Connection[tuple[object, ...]]:
    return psycopg.connect(settings.postgres_dsn, autocommit=True)


def test_table_matches_the_data_model(portfolio: PortfolioStore, settings: Settings) -> None:
    portfolio.ensure_schema()  # idempotente
    with _conn(settings) as conn:
        rows = conn.execute(
            "SELECT column_name, data_type, is_nullable, character_maximum_length, "
            "numeric_precision, numeric_scale FROM information_schema.columns "
            "WHERE table_name = 'portfolio'"
        ).fetchall()
        pk = conn.execute(
            "SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid "
            "AND a.attnum = ANY(i.indkey) WHERE i.indrelid = 'portfolio'::regclass "
            "AND i.indisprimary"
        ).fetchall()
        indexes = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE tablename = 'portfolio'"
        ).fetchall()
    found = {r[0]: r for r in rows}
    assert set(found) == set(EXPECTED_COLUMNS)
    for name, (kind, size) in EXPECTED_COLUMNS.items():
        _, data_type, nullable, char_len, precision, scale = found[name]
        assert data_type == kind, name
        assert nullable == "NO", name
        if isinstance(size, tuple):
            assert (precision, scale) == size, name
        elif size is not None:
            assert char_len == size, name
    assert pk == [("customer_id",)]
    assert any("(band)" in str(i[0]) for i in indexes)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("score", 1001),
        ("score", -1),
        ("band", "Z"),
        ("pd_12m", Decimal("1.5")),
        ("monthly_income", Decimal("0")),
        ("total_debt", Decimal("-1")),
        ("monthly_debt_payment", Decimal("-0.01")),
        ("credit_history_months", -1),
        ("late_payments_24m", -1),
        ("worst_delay_days_24m", -1),
        ("past_defaults", -1),
        ("customer_id", "a.b"),
    ],
)
def test_database_constraints_reject_invalid_rows(
    portfolio: PortfolioStore, settings: Settings, column: str, value: object
) -> None:
    row: dict[str, object] = {
        "customer_id": "cli-1", "proposal_id": UUID(int=1), "decision_id": UUID(int=2),
        "decided_at": T0, "model_version": "m", "score": 500, "band": "C",
        "pd_12m": Decimal("0.1"), "monthly_income": Decimal("1000"), "total_debt": Decimal("0"),
        "monthly_debt_payment": Decimal("0"), "credit_history_months": 1, "late_payments_24m": 0,
        "worst_delay_days_24m": 0, "past_defaults": 0, "has_open_default": False,
        "input_hash": "0" * 64,
    }  # fmt: skip
    row[column] = value
    cols = ", ".join(row)
    marks = ", ".join(f"%({c})s" for c in row)
    with _conn(settings) as conn, pytest.raises(errors.CheckViolation):
        conn.execute(f"INSERT INTO portfolio ({cols}) VALUES ({marks})", row)


def test_first_decision_creates_the_position(portfolio: PortfolioStore) -> None:
    proposal = make_proposal()
    decision = make_decision(proposal)
    assert portfolio.apply(decision, proposal) is True
    position = portfolio.get("cli-0001")
    assert position is not None
    assert position.decision_id == decision.decision_id
    assert position.proposal_id == proposal.proposal_id
    assert (position.score, position.band, position.pd_12m) == (632, Band.C, Decimal("0.0895"))
    assert position.data == EXAMPLE
    assert position.decided_at == T0 and position.input_hash == decision.input_hash
    assert str(position.data.monthly_income) == "3000.00"


def test_newer_decision_replaces_and_older_is_ignored(portfolio: PortfolioStore) -> None:
    first = make_proposal()
    second = make_proposal(data=with_data(EXAMPLE, past_defaults=1))
    d_first = make_decision(first, evaluated_at=T0)
    d_second = make_decision(second, evaluated_at=T0 + timedelta(seconds=1))
    portfolio.apply(d_first, first)
    assert portfolio.apply(d_second, second) is True
    current = portfolio.get("cli-0001")
    assert current is not None and current.decision_id == d_second.decision_id
    assert current.data.past_defaults == 1

    assert portfolio.apply(d_first, first) is False  # chegou atrasada
    again = portfolio.get("cli-0001")
    assert again == current


def test_equal_timestamps_are_decided_by_the_larger_decision_id(portfolio: PortfolioStore) -> None:
    proposal = make_proposal()
    small = make_decision(proposal, decision_id=UUID(int=1), evaluated_at=T0)
    large = make_decision(proposal, decision_id=UUID(int=2), evaluated_at=T0)
    portfolio.apply(large, proposal)
    assert portfolio.apply(small, proposal) is False
    position = portfolio.get("cli-0001")
    assert position is not None and position.decision_id == large.decision_id


def test_concurrent_applies_end_on_the_latest_decision(portfolio: PortfolioStore) -> None:
    def race(index: int) -> UUID:
        customer = f"cli-{index:04d}"
        older_p = make_proposal(customer_id=customer)
        newer_p = make_proposal(customer_id=customer, data=with_data(EXAMPLE, past_defaults=2))
        older = make_decision(older_p, evaluated_at=T0)
        newer = make_decision(newer_p, evaluated_at=T0 + timedelta(seconds=1))
        barrier = threading.Barrier(2)
        pairs = [(older, older_p), (newer, newer_p)]
        if index % 2:
            pairs.reverse()  # metade das corridas começa pela decisão mais nova

        def run(pair: tuple[DecisionRecord, ProposalRecord]) -> None:
            barrier.wait()
            portfolio.apply(pair[0], pair[1])

        with ThreadPoolExecutor(2) as pool:
            list(pool.map(run, pairs))
        return newer.decision_id

    expected = {f"cli-{i:04d}": race(i) for i in range(40)}
    for customer, decision_id in expected.items():
        position = portfolio.get(customer)
        assert position is not None and position.decision_id == decision_id, customer


def test_unknown_customer_has_no_position(portfolio: PortfolioStore) -> None:
    assert portfolio.get("ninguem") is None


def test_whole_table_is_readable_with_plain_sql_for_the_batch(
    portfolio: PortfolioStore, settings: Settings
) -> None:
    for i in range(3):
        proposal = make_proposal(customer_id=f"cli-{i}")
        portfolio.apply(make_decision(proposal), proposal)
    with _conn(settings) as conn:
        rows = conn.execute(
            "SELECT customer_id, score, band, monthly_income, has_open_default FROM portfolio "
            "ORDER BY customer_id"
        ).fetchall()
    assert [r[0] for r in rows] == ["cli-0", "cli-1", "cli-2"]
    assert all(isinstance(r[1], int) and isinstance(r[3], Decimal) for r in rows)
    assert sorted(p.customer_id for p in portfolio.iter_all()) == ["cli-0", "cli-1", "cli-2"]


def test_unreachable_postgres_raises_storage_unavailable() -> None:
    dead = PortfolioStore("postgresql://u:p@127.0.0.1:1/db", timeout=0.5)
    dead.open()
    try:
        with pytest.raises(StorageUnavailable):
            dead.get("cli-0001")
    finally:
        dead.close()
