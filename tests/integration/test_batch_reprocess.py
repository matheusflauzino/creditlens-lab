import json
from datetime import date

import psycopg
import pytest
from pyspark.sql import SparkSession

from creditlens.batch import publish
from creditlens.batch.cli import main
from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.batch.publish import key_dir
from creditlens.config import Settings
from creditlens.scoring.types import MODEL_VERSION
from creditlens.synthetic.portfolio import load_portfolio

pytestmark = pytest.mark.integration

D1, D2 = date(2026, 12, 17), date(2026, 12, 18)


def test_dates_coexist_and_reprocessing_one_leaves_the_other(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=30, seed=41)
    run_batch(batch_settings, D1, spark=spark)
    run_batch(batch_settings, D2, spark=spark)
    out = batch_settings.output_dir
    d2_manifest = (key_dir(out, D2, MODEL_VERSION) / "manifest.json").read_bytes()

    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        conn.execute(
            "UPDATE portfolio SET decision_id = gen_random_uuid() WHERE customer_id = 'cli-000001'"
        )
    again = run_batch(batch_settings, D1, spark=spark)  # reprocessa só D1

    d1 = json.loads((key_dir(out, D1, MODEL_VERSION) / "manifest.json").read_text())
    assert d1["execution_id"] == again.execution_id
    assert (key_dir(out, D2, MODEL_VERSION) / "manifest.json").read_bytes() == d2_manifest
    assert key_dir(out, D1, MODEL_VERSION).exists() and key_dir(out, D2, MODEL_VERSION).exists()


@pytest.mark.parametrize(
    ("value", "message"),
    [("2999-01-01", "futuro"), ("18/12/2026", "inválida"), ("2026-13-40", "inválida")],
)
def test_invalid_or_future_dates_are_refused_with_code_2(
    value: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["--reference-date", value], env={"POSTGRES_DSN": "postgresql://u:p@h/db"})
    assert code == 2
    assert message in capsys.readouterr().err


def test_missing_configuration_is_refused_with_code_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--reference-date", "2026-12-18"], env={}) == 2
    assert "POSTGRES_DSN" in capsys.readouterr().err


def test_a_second_execution_for_the_same_key_is_refused_but_other_keys_run(
    spark: SparkSession,
    batch_settings: BatchSettings,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    load_portfolio(settings.postgres_dsn, customers=20, seed=42)
    env = {"POSTGRES_DSN": settings.postgres_dsn}
    out = str(batch_settings.output_dir)
    with publish.key_lock(batch_settings.output_dir, D2, MODEL_VERSION):
        busy = main(["--reference-date", D2.isoformat(), "--output-dir", out], env=env, spark=spark)
        assert busy == 2
        assert "em andamento" in capsys.readouterr().err
        free = main(["--reference-date", D1.isoformat(), "--output-dir", out], env=env, spark=spark)
        assert free == 0
