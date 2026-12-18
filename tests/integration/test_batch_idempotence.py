import json
from datetime import date
from pathlib import Path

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


def _rows(folder: Path) -> list[dict[str, object]]:
    return sorted(
        pq.read_table(folder / "results").to_pylist(), key=lambda r: str(r["customer_id"])
    )


def test_same_snapshot_gives_the_same_result_without_duplicates(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=80, seed=21)
    first = run_batch(batch_settings, DAY, spark=spark)
    folder = key_dir(batch_settings.output_dir, DAY, MODEL_VERSION)
    rows_before, report_before = _rows(folder), (folder / "report.json").read_bytes()

    second = run_batch(batch_settings, DAY, spark=spark)

    assert second.execution_id == first.execution_id
    assert _rows(folder) == rows_before
    assert len(_rows(folder)) == 80
    assert (folder / "report.json").read_bytes() == report_before
    assert len(list((batch_settings.output_dir / "runs").glob("*.json"))) == 2
    assert not list((batch_settings.output_dir / ".staging").iterdir())


def test_a_changed_snapshot_replaces_the_whole_result(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=40, seed=22)
    first = run_batch(batch_settings, DAY, spark=spark)
    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        conn.execute(
            "UPDATE portfolio SET decision_id = gen_random_uuid() WHERE customer_id = 'cli-000000'"
        )

    second = run_batch(batch_settings, DAY, spark=spark)

    assert second.execution_id != first.execution_id
    folder = key_dir(batch_settings.output_dir, DAY, MODEL_VERSION)
    rows = _rows(folder)
    assert len(rows) == 40
    assert {r["execution_id"] for r in rows} == {second.execution_id}
    assert json.loads((folder / "manifest.json").read_text())["execution_id"] == second.execution_id
