import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.identity import snapshot_fingerprint
from creditlens.batch.job import run_batch
from creditlens.config import Settings
from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.types import MODEL_VERSION
from creditlens.storage.portfolio_store import PortfolioStore
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)


def key_dir(settings: BatchSettings, day: date = DAY) -> Path:
    return (
        settings.output_dir / f"reference_date={day.isoformat()}" / f"model_version={MODEL_VERSION}"
    )


def all_positions(settings: Settings) -> list:  # type: ignore[type-arg]
    store = PortfolioStore.from_settings(settings)
    store.open()
    try:
        return list(store.iter_all())
    finally:
        store.close()


def test_one_result_per_customer_with_the_api_values(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=200, seed=11)
    before = all_positions(settings)

    record = run_batch(batch_settings, DAY, spark=spark)

    table = pq.read_table(key_dir(batch_settings) / "results")
    assert table.num_rows == 200
    schema = table.schema
    assert schema.field("pd_12m").type == pa.decimal128(5, 4)
    assert schema.field("exposure").type == pa.decimal128(14, 2)
    assert schema.field("expected_default").type == pa.decimal128(19, 6)
    assert schema.field("score").type == pa.int32()
    assert schema.field("reference_date").type == pa.date32()
    rows = {r["customer_id"]: r for r in table.to_pylist()}
    assert set(rows) == {p.customer_id for p in before}

    manifest = json.loads((key_dir(batch_settings) / "manifest.json").read_text())
    assert manifest["status"] == "success"
    assert (manifest["rows_read"], manifest["rows_written"]) == (200, 200)
    assert manifest["execution_id"] == record.execution_id
    for position in before:
        row = rows[position.customer_id]
        result = evaluate(position.data)
        assert (row["score"], row["band"], row["pd_12m"]) == (
            result.score,
            result.band.value,
            result.pd_12m,
        )
        assert row["input_hash"] == result.input_hash
        assert row["model_version"] == MODEL_VERSION
        assert row["execution_id"] == record.execution_id and row["reference_date"] == DAY
        assert row["exposure"] == position.data.total_debt
        assert row["expected_default"] == result.pd_12m * position.data.total_debt
        assert isinstance(row["expected_default"], Decimal)
        assert row["stored_band"] == position.band.value
        assert row["stored_model_version"] == position.model_version


def test_the_portfolio_is_untouched_and_the_fingerprint_matches_python(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=60, seed=12)
    before = all_positions(settings)
    record = run_batch(batch_settings, DAY, spark=spark)
    assert all_positions(settings) == before
    expected = snapshot_fingerprint((p.customer_id, str(p.decision_id)) for p in before)
    assert record.snapshot_fingerprint == expected
