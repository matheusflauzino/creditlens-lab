from decimal import Decimal

import pytest

from creditlens.batch.validate import validate_row
from creditlens.config import Settings
from creditlens.records import PortfolioPosition
from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.types import MODEL_VERSION
from creditlens.storage.portfolio_store import PortfolioStore
from creditlens.synthetic.portfolio import load_portfolio, main

pytestmark = pytest.mark.integration


def _positions(settings: Settings) -> list[PortfolioPosition]:
    store = PortfolioStore.from_settings(settings)
    store.open()
    try:
        return list(store.iter_all())
    finally:
        store.close()


def test_rows_match_evaluate(settings: Settings) -> None:
    assert load_portfolio(settings.postgres_dsn, customers=50, seed=1) == 50
    positions = _positions(settings)
    assert len(positions) == 50
    assert {p.customer_id for p in positions} == {f"cli-{i:06d}" for i in range(50)}
    for position in positions:
        result = evaluate(position.data)
        assert position.model_version == MODEL_VERSION
        assert (position.score, position.band, position.pd_12m) == (
            result.score,
            result.band,
            result.pd_12m,
        )
        assert position.input_hash == result.input_hash
        assert validate_row(position.data) is None


def test_same_seed_same_portfolio_and_reset_clears(settings: Settings) -> None:
    load_portfolio(settings.postgres_dsn, customers=30, seed=5)
    first = {p.customer_id: (p.decision_id, p.data, p.decided_at) for p in _positions(settings)}
    load_portfolio(settings.postgres_dsn, customers=30, seed=5, reset=True)
    second = {p.customer_id: (p.decision_id, p.data, p.decided_at) for p in _positions(settings)}
    assert first == second
    load_portfolio(settings.postgres_dsn, customers=10, seed=6, reset=True)
    assert len(_positions(settings)) == 10


def test_invalid_rate_creates_exactly_that_many_rule_violations(settings: Settings) -> None:
    load_portfolio(settings.postgres_dsn, customers=400, seed=3, invalid_rate=0.05)
    invalid = [p for p in _positions(settings) if validate_row(p.data) is not None]
    assert len(invalid) == 20  # round(400 * 0.05); as linhas passaram nos CHECK do banco


def test_old_model_version_is_stored_and_moves_some_bands(settings: Settings) -> None:
    load_portfolio(settings.postgres_dsn, customers=300, seed=4, model_version="scorecard-0.9.0")
    positions = _positions(settings)
    assert {p.model_version for p in positions} == {"scorecard-0.9.0"}
    moved = sum(1 for p in positions if p.band != evaluate(p.data).band)
    assert moved > 0
    assert all(Decimal(0) <= p.pd_12m <= Decimal(1) for p in positions)


def test_cli_fails_clearly_without_dsn(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--customers", "5"], env={}) == 2
    assert "POSTGRES_DSN" in capsys.readouterr().err


def test_cli_loads_with_the_dsn(settings: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    env = {"POSTGRES_DSN": settings.postgres_dsn}
    assert main(["--customers", "7", "--seed", "2", "--reset"], env=env) == 0
    assert "7" in capsys.readouterr().out
    assert len(_positions(settings)) == 7
