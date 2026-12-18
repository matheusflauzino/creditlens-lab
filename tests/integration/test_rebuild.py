"""SC-006: a carteira refeita só pelo histórico é idêntica à existente."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import count

import psycopg
import pytest
from creditlens.rebuild import rebuild_portfolio
from creditlens.storage.portfolio_store import PortfolioStore

from creditlens.config import Settings
from creditlens.records import DecisionRecord, PortfolioPosition
from creditlens.service import EvaluationService
from creditlens.storage.audit_store import AuditStore
from creditlens.synthetic.generator import generate_proposals

pytestmark = pytest.mark.integration

CUSTOMERS = 1000
EVALUATIONS = 2500
SEED = 20261218


def _ticking_clock() -> Callable[[], datetime]:
    ticks = count()
    start = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    return lambda: start + timedelta(milliseconds=next(ticks))


def _snapshot(portfolio: PortfolioStore) -> dict[str, PortfolioPosition]:
    return {p.customer_id: p for p in portfolio.iter_all()}


def test_rebuilt_portfolio_equals_the_live_one_and_rebuild_is_idempotent(
    audit: AuditStore, portfolio: PortfolioStore, settings: Settings
) -> None:
    service = EvaluationService(audit, portfolio, clock=_ticking_clock())
    last: dict[str, DecisionRecord] = {}
    for index, data in enumerate(generate_proposals(EVALUATIONS, SEED)):
        # os primeiros CUSTOMERS clientes aparecem uma vez; os demais avaliados voltam a aparecer
        customer = f"cli-{index % CUSTOMERS:04d}"
        last[customer] = service.evaluate_new(data, customer_id=customer, requester="lote")

    live = _snapshot(portfolio)
    assert len(live) == CUSTOMERS
    assert all(live[c].decision_id == d.decision_id for c, d in last.items())

    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        conn.execute("TRUNCATE portfolio")
    assert _snapshot(portfolio) == {}

    assert rebuild_portfolio(audit, portfolio) == CUSTOMERS
    assert _snapshot(portfolio) == live

    assert rebuild_portfolio(audit, portfolio) == CUSTOMERS  # idempotente
    assert _snapshot(portfolio) == live
