"""SC-002: o lote e a avaliação individual dão o mesmo resultado."""

from datetime import date

import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.config import Settings
from creditlens.scoring.evaluate import evaluate
from creditlens.storage.portfolio_store import PortfolioStore
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)
CUSTOMERS = 10_000


def test_batch_equals_evaluate_for_ten_thousand_proposals(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=CUSTOMERS, seed=2026)
    store = PortfolioStore.from_settings(settings)
    store.open()
    try:
        positions = {p.customer_id: p for p in store.iter_all()}
    finally:
        store.close()

    # a amostra precisa cobrir todas as faixas e os dois tetos do modelo
    results = {p.customer_id: evaluate(p.data) for p in positions.values()}
    assert {r.band.value for r in results.values()} == {"A", "B", "C", "D", "E"}
    assert any(p.data.has_open_default for p in positions.values())
    assert any(p.data.monthly_debt_payment > p.data.monthly_income for p in positions.values())

    run_batch(batch_settings, DAY, spark=spark)
    path = (
        batch_settings.output_dir
        / f"reference_date={DAY.isoformat()}"
        / f"model_version={next(iter(results.values())).model_version}"
        / "results"
    )
    rows = pq.read_table(path).to_pylist()
    assert len(rows) == CUSTOMERS
    mismatches = [
        row["customer_id"]
        for row in rows
        if (row["score"], row["band"], row["pd_12m"], row["input_hash"], row["model_version"])
        != (
            results[row["customer_id"]].score,
            results[row["customer_id"]].band.value,
            results[row["customer_id"]].pd_12m,
            results[row["customer_id"]].input_hash,
            results[row["customer_id"]].model_version,
        )
    ]
    assert mismatches == []
