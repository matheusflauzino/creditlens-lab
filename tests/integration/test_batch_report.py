import json
from collections import defaultdict
from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import jsonschema
import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.job import run_batch
from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.types import Band
from creditlens.storage.portfolio_store import PortfolioStore
from tests.factories import EXAMPLE, make_decision, make_proposal, with_data

pytestmark = pytest.mark.integration

DAY = date(2026, 12, 18)
SCHEMA = json.loads(
    Path("specs/003-batch-inadimplencia-esperada/contracts/manifest.schema.json").read_text()
)

# dez clientes de valores conhecidos, espalhados pelas faixas
DATAS = [
    EXAMPLE,
    with_data(EXAMPLE, total_debt=Decimal("0.00"), monthly_debt_payment=Decimal("0.00"),
              late_payments_24m=0, worst_delay_days_24m=0),
    with_data(EXAMPLE, has_open_default=True),
    with_data(EXAMPLE, monthly_income=Decimal("20000.00"), total_debt=Decimal("1000.00"),
              monthly_debt_payment=Decimal("100.00"), late_payments_24m=0, worst_delay_days_24m=0,
              credit_history_months=200),
    with_data(EXAMPLE, past_defaults=3),
    with_data(EXAMPLE, monthly_income=Decimal("1500.00"), monthly_debt_payment=Decimal("2000.00")),
    with_data(EXAMPLE, total_debt=Decimal("250.75")),
    with_data(EXAMPLE, credit_history_months=0),
    with_data(EXAMPLE, late_payments_24m=6, worst_delay_days_24m=300),
    with_data(EXAMPLE, total_debt=Decimal("0.00"), monthly_debt_payment=Decimal("0.00"),
              late_payments_24m=0, worst_delay_days_24m=0, credit_history_months=300),
]  # fmt: skip


def _load(portfolio: PortfolioStore, model_version: str | None = None, band: Band | None = None):  # type: ignore[no-untyped-def]
    for index, data in enumerate(DATAS):
        proposal = make_proposal(customer_id=f"c{index:02d}", data=data)
        decision = make_decision(proposal)
        if model_version is not None:
            decision = replace(decision, model_version=model_version, band=band or decision.band)
        portfolio.apply(decision, proposal)


def test_report_matches_an_independent_hand_calculation(
    spark: SparkSession, batch_settings: BatchSettings, portfolio: PortfolioStore
) -> None:
    _load(portfolio)
    record = run_batch(batch_settings, DAY, spark=spark)
    folder = (
        batch_settings.output_dir
        / f"reference_date={DAY}"
        / f"model_version={record.model_version}"
    )
    document = json.loads((folder / "report.json").read_text())
    jsonschema.validate(document, {"$defs": SCHEMA["$defs"], "$ref": "#/$defs/Report"})
    jsonschema.validate(
        json.loads((folder / "manifest.json").read_text()),
        {"$defs": SCHEMA["$defs"], "$ref": "#/$defs/Manifest"},
    )

    # gabarito independente: Decimal puro sobre o evaluate()
    customers: dict[str, int] = defaultdict(int)
    exposure: dict[str, Decimal] = defaultdict(Decimal)
    pd_sum: dict[str, Decimal] = defaultdict(Decimal)
    expected: dict[str, Decimal] = defaultdict(Decimal)
    for data in DATAS:
        result = evaluate(data)
        band = result.band.value
        customers[band] += 1
        exposure[band] += data.total_debt
        pd_sum[band] += result.pd_12m
        expected[band] += result.pd_12m * data.total_debt
    for line in document["bands"]:
        band = line["band"]
        assert line["customers"] == customers[band]
        assert Decimal(line["exposure"]) == exposure[band]
        assert Decimal(line["expected_default"]) == expected[band]
        average = (pd_sum[band] / customers[band]) if customers[band] else Decimal(0)
        assert Decimal(line["avg_pd_12m"]) == average.quantize(Decimal("0.0001"), ROUND_HALF_UP)
    assert document["total"]["customers"] == 10
    assert Decimal(document["total"]["expected_default"]) == sum(expected.values(), Decimal(0))
    assert document["counts"] == {
        "rows_read": 10, "rows_written": 10, "rows_rejected": 0, "divergences": 0
    }  # fmt: skip
    assert document["migration"] == []  # mesma versão da carteira
    markdown = (folder / "report.md").read_text()
    assert all(f"| {b} |" in markdown for b in "ABCDE") and "| Total |" in markdown


def test_old_model_version_produces_the_band_migration(
    spark: SparkSession, batch_settings: BatchSettings, portfolio: PortfolioStore
) -> None:
    _load(portfolio, model_version="scorecard-0.9.0", band=Band.A)
    record = run_batch(batch_settings, DAY, spark=spark)
    folder = (
        batch_settings.output_dir
        / f"reference_date={DAY}"
        / f"model_version={record.model_version}"
    )
    document = json.loads((folder / "report.json").read_text())
    moved: dict[tuple[str, str], int] = defaultdict(int)
    for data in DATAS:
        new_band = evaluate(data).band.value
        if new_band != "A":
            moved[("A", new_band)] += 1
    assert moved  # o cenário precisa mover alguém
    got = {(m["from_band"], m["to_band"]): m["customers"] for m in document["migration"]}
    assert got == dict(moved)
    assert "migração" in (folder / "report.md").read_text().lower()
