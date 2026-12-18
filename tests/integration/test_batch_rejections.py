import json
from collections import Counter
from datetime import date

import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.batch.publish import key_dir
from creditlens.batch.validate import validate_row
from creditlens.config import Settings
from creditlens.scoring.types import MODEL_VERSION
from creditlens.storage.portfolio_store import PortfolioStore
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)


def test_one_percent_of_invalid_rows_are_rejected_with_their_reasons(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=2000, seed=51, invalid_rate=0.01)
    store = PortfolioStore.from_settings(settings)
    store.open()
    try:
        positions = list(store.iter_all())
    finally:
        store.close()
    expected = {p.customer_id: validate_row(p.data) for p in positions if validate_row(p.data)}
    assert len(expected) == 20

    record = run_batch(batch_settings, DAY, spark=spark)

    folder = key_dir(batch_settings.output_dir, DAY, MODEL_VERSION)
    rejected = pq.read_table(folder / "rejections").to_pylist()
    assert {r["customer_id"]: r["reason"] for r in rejected} == expected
    assert all(
        r["execution_id"] == record.execution_id and r["reference_date"] == DAY for r in rejected
    )

    results = pq.read_table(folder / "results").to_pylist()
    assert {r["customer_id"] for r in results}.isdisjoint(expected)
    assert (record.rows_read, record.rows_written, record.rows_rejected) == (2000, 1980, 20)
    assert record.rows_read == record.rows_written + record.rows_rejected

    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["rejections_by_reason"] == dict(Counter(expected.values()))
    report = json.loads((folder / "report.json").read_text())
    assert report["counts"]["rows_rejected"] == 20
    assert report["total"]["customers"] == 1980  # rejeitados fora das somas
