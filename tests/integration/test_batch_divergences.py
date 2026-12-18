import json
from datetime import date

import psycopg
import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.batch.publish import key_dir
from creditlens.config import Settings
from creditlens.scoring.types import MODEL_VERSION
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)

TAMPER = {
    "cli-000000": "score = CASE WHEN score > 500 THEN score - 1 ELSE score + 1 END",
    "cli-000001": "band = CASE band WHEN 'A' THEN 'B' ELSE 'A' END",
    "cli-000002": "pd_12m = CASE WHEN pd_12m > 0.5 THEN pd_12m - 0.0001 ELSE pd_12m + 0.0001 END",
    "cli-000003": "input_hash = repeat('0', 64)",
    "cli-000004": "score = CASE WHEN score > 500 THEN score - 1 ELSE score + 1 END, "
    "band = CASE band WHEN 'A' THEN 'B' ELSE 'A' END",
}
EXPECTED_FIELDS = {
    "cli-000000": "score",
    "cli-000001": "band",
    "cli-000002": "pd_12m",
    "cli-000003": "input_hash",
    "cli-000004": "score,band",
}


def test_only_same_version_rows_that_differ_are_listed_with_their_fields(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=100, seed=71)
    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        for customer, assignment in TAMPER.items():
            conn.execute(f"UPDATE portfolio SET {assignment} WHERE customer_id = '{customer}'")
        # outra versão do modelo: diferença esperada, não é divergência
        conn.execute(
            "UPDATE portfolio SET model_version = 'scorecard-0.9.0', score = 0 "
            "WHERE customer_id = 'cli-000005'"
        )

    record = run_batch(batch_settings, DAY, spark=spark)

    folder = key_dir(batch_settings.output_dir, DAY, MODEL_VERSION)
    rows = pq.read_table(folder / "divergences").to_pylist()
    assert {r["customer_id"]: r["fields"] for r in rows} == EXPECTED_FIELDS
    assert all(r["execution_id"] == record.execution_id for r in rows)
    row = next(r for r in rows if r["customer_id"] == "cli-000003")
    assert row["stored_input_hash"] == "0" * 64 and row["input_hash"] != row["stored_input_hash"]
    assert record.divergences == 5
    assert json.loads((folder / "manifest.json").read_text())["divergences"] == 5
    assert json.loads((folder / "report.json").read_text())["counts"]["divergences"] == 5


def test_a_consistent_portfolio_has_no_divergences(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=100, seed=72)
    record = run_batch(batch_settings, DAY, spark=spark)
    assert record.divergences == 0
    folder = key_dir(batch_settings.output_dir, DAY, MODEL_VERSION)
    assert pq.read_table(folder / "divergences").num_rows == 0
