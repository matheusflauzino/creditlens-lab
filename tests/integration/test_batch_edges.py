import json
from datetime import date
from decimal import Decimal

import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.batch.publish import key_dir
from creditlens.config import Settings
from creditlens.scoring.types import MODEL_VERSION
from creditlens.storage.portfolio_store import PortfolioStore
from creditlens.synthetic.portfolio import load_portfolio
from tests.factories import EXAMPLE, make_decision, make_proposal, with_data

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)


def _folder(settings: BatchSettings):  # type: ignore[no-untyped-def]
    return key_dir(settings.output_dir, DAY, MODEL_VERSION)


def test_an_empty_portfolio_ends_cleanly_with_a_zero_report(
    spark: SparkSession, batch_settings: BatchSettings, portfolio: PortfolioStore
) -> None:
    record = run_batch(batch_settings, DAY, spark=spark)
    assert (record.rows_read, record.rows_written, record.rows_rejected) == (0, 0, 0)
    folder = _folder(batch_settings)
    assert pq.read_table(folder / "results").num_rows == 0
    report = json.loads((folder / "report.json").read_text())
    assert report["total"]["customers"] == 0 and report["total"]["expected_default"] == "0.000000"
    assert [b["customers"] for b in report["bands"]] == [0] * 5
    assert "nenhuma linha válida" in (folder / "report.md").read_text().lower()


def test_a_fully_invalid_portfolio_ends_cleanly(
    spark: SparkSession, batch_settings: BatchSettings, settings: Settings
) -> None:
    load_portfolio(settings.postgres_dsn, customers=15, seed=61, invalid_rate=1.0)
    record = run_batch(batch_settings, DAY, spark=spark)
    assert (record.rows_read, record.rows_written, record.rows_rejected) == (15, 0, 15)
    folder = _folder(batch_settings)
    assert pq.read_table(folder / "rejections").num_rows == 15
    assert json.loads((folder / "report.json").read_text())["total"]["customers"] == 0


def test_a_customer_without_debt_counts_in_the_band_with_zero_loss(
    spark: SparkSession, batch_settings: BatchSettings, portfolio: PortfolioStore
) -> None:
    data = with_data(
        EXAMPLE,
        total_debt=Decimal("0.00"),
        monthly_debt_payment=Decimal("0.00"),
        late_payments_24m=0,
        worst_delay_days_24m=0,
    )
    proposal = make_proposal(customer_id="sem-divida", data=data)
    portfolio.apply(make_decision(proposal), proposal)
    run_batch(batch_settings, DAY, spark=spark)
    folder = _folder(batch_settings)
    row = pq.read_table(folder / "results").to_pylist()[0]
    assert row["exposure"] == Decimal("0.00") and row["expected_default"] == Decimal("0.000000")
    report = json.loads((folder / "report.json").read_text())
    line = next(b for b in report["bands"] if b["band"] == row["band"])
    assert line["customers"] == 1 and line["expected_default"] == "0.000000"
