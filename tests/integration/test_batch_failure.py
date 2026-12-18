import json
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.cli import main
from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.batch.publish import key_dir
from creditlens.config import Settings
from creditlens.scoring.types import MODEL_VERSION
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)


def _cli(settings: BatchSettings, dsn: str, spark: SparkSession) -> int:
    argv = ["--reference-date", DAY.isoformat(), "--output-dir", str(settings.output_dir)]
    return main(argv, env={"POSTGRES_DSN": dsn}, spark=spark)


def _snapshot(folder: Path) -> tuple[bytes, list[dict[str, object]]]:
    rows = sorted(
        pq.read_table(folder / "results").to_pylist(), key=lambda r: str(r["customer_id"])
    )
    return (folder / "manifest.json").read_bytes(), rows


def test_failure_keeps_the_previous_result_and_leaves_no_trace(
    spark: SparkSession,
    batch_settings: BatchSettings,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    load_portfolio(settings.postgres_dsn, customers=50, seed=31)
    run_batch(batch_settings, DAY, spark=spark)
    folder = key_dir(batch_settings.output_dir, DAY, MODEL_VERSION)
    before = _snapshot(folder)

    monkeypatch.setenv("BATCH_FAIL_AT", "publish")
    assert _cli(batch_settings, settings.postgres_dsn, spark) == 1

    assert _snapshot(folder) == before  # o resultado anterior segue válido e intacto
    assert not list((batch_settings.output_dir / ".staging").iterdir())
    failures = [
        json.loads(p.read_text())
        for p in (batch_settings.output_dir / "runs").glob("*.json")
        if json.loads(p.read_text())["status"] == "failure"
    ]
    assert len(failures) == 1
    assert "falha injetada" in failures[0]["error"]
    assert failures[0]["rows_written"] == 0

    monkeypatch.delenv("BATCH_FAIL_AT")
    assert _cli(batch_settings, settings.postgres_dsn, spark) == 0
    assert _snapshot(folder)[1] == before[1]  # igual a uma execução limpa


def test_failure_without_a_previous_result_creates_no_directory(
    spark: SparkSession,
    batch_settings: BatchSettings,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    load_portfolio(settings.postgres_dsn, customers=20, seed=32)
    monkeypatch.setenv("BATCH_FAIL_AT", "publish")
    assert _cli(batch_settings, settings.postgres_dsn, spark) == 1
    assert not key_dir(batch_settings.output_dir, DAY, MODEL_VERSION).exists()
    assert not list((batch_settings.output_dir / ".staging").iterdir())
