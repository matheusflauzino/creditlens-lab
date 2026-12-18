import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import jsonschema
from creditlens.batch.report import (
    BandSums,
    build_report,
    render_json,
    render_markdown,
)

from creditlens.batch.models import Counts

SCHEMA = json.loads(
    Path("specs/003-batch-inadimplencia-esperada/contracts/manifest.schema.json").read_text()
)
FINGERPRINT = "ab" * 32


def _build(sums: dict[str, BandSums], migration: dict[tuple[str, str], int] | None = None):  # type: ignore[no-untyped-def]
    customers = sum(s.customers for s in sums.values())
    return build_report(
        execution_id="2026-12-18_scorecard-1.0.0_abababababab",
        reference_date=date(2026, 12, 18),
        model_version="scorecard-1.0.0",
        fingerprint=FINGERPRINT,
        counts=Counts(rows_read=customers, rows_written=customers, rows_rejected=0, divergences=0),
        band_sums=sums,
        migration=migration or {},
    )


# A: 2 clientes, dívidas 1000.00 e 3000.50, PD 0.0100 e 0.0200
#    esperada = 0.01*1000.00 + 0.02*3000.50 = 10.000000 + 60.010000 = 70.010000
# C: 1 cliente, dívida 500.00, PD 0.1000 -> esperada 50.000000
SUMS = {
    "A": BandSums(2, Decimal("4000.50"), Decimal("0.0300"), Decimal("70.010000")),
    "C": BandSums(1, Decimal("500.00"), Decimal("0.1000"), Decimal("50.000000")),
}


def test_bands_and_total_are_computed_by_hand() -> None:
    report = _build(SUMS)
    by_band = {line.band: line for line in report.bands}
    assert [line.band for line in report.bands] == ["A", "B", "C", "D", "E"]
    a = by_band["A"]
    assert (a.customers, a.exposure, a.avg_pd_12m, a.expected_default) == (
        2,
        Decimal("4000.50"),
        Decimal("0.0150"),
        Decimal("70.010000"),
    )
    total = report.total
    assert total.band is None
    assert (total.customers, total.exposure) == (3, Decimal("4500.50"))
    assert total.expected_default == Decimal("120.010000")
    assert total.avg_pd_12m == Decimal("0.0433")  # 0.1300 / 3 = 0.04333...: média sobre o total


def test_empty_bands_stay_with_zeros() -> None:
    report = _build(SUMS)
    empty = next(line for line in report.bands if line.band == "B")
    assert (empty.customers, empty.exposure, empty.avg_pd_12m, empty.expected_default) == (
        0,
        Decimal("0.00"),
        Decimal("0.0000"),
        Decimal("0.000000"),
    )
    assert str(empty.exposure) == "0.00" and str(empty.avg_pd_12m) == "0.0000"


def test_bands_add_up_to_the_total() -> None:
    report = _build(SUMS)
    assert sum(line.customers for line in report.bands) == report.total.customers
    assert sum((line.exposure for line in report.bands), Decimal(0)) == report.total.exposure
    assert (
        sum((line.expected_default for line in report.bands), Decimal(0))
        == report.total.expected_default
    )


def test_average_pd_rounds_half_up_to_four_places() -> None:
    half = _build({"A": BandSums(2, Decimal("1.00"), Decimal("0.0001"), Decimal("0.000100"))})
    assert half.bands[0].avg_pd_12m == Decimal("0.0001")  # 0.00005 sobe
    below = _build({"A": BandSums(3, Decimal("1.00"), Decimal("0.0001"), Decimal("0.000100"))})
    assert below.bands[0].avg_pd_12m == Decimal("0.0000")  # 0.0000333 desce


def test_empty_portfolio_gives_a_zero_report() -> None:
    report = _build({})
    assert report.total.customers == 0
    assert report.total.avg_pd_12m == Decimal("0.0000")
    assert all(line.customers == 0 for line in report.bands)
    jsonschema.validate(
        json.loads(render_json(report)), {**{"$defs": SCHEMA["$defs"]}, "$ref": "#/$defs/Report"}
    )


def test_migration_is_sorted_and_only_what_was_given() -> None:
    report = _build(SUMS, {("C", "A"): 4, ("B", "C"): 2})
    assert [(m.from_band, m.to_band, m.customers) for m in report.migration] == [
        ("B", "C", 2),
        ("C", "A", 4),
    ]
    assert _build(SUMS).migration == ()


def test_json_follows_the_contract_has_no_clock_and_is_deterministic() -> None:
    report = _build(SUMS, {("C", "A"): 1})
    text = render_json(report)
    assert text == render_json(_build(SUMS, {("C", "A"): 1}))
    document = json.loads(text)
    jsonschema.validate(document, {"$defs": SCHEMA["$defs"], "$ref": "#/$defs/Report"})
    assert "started_at" not in text and "finished_at" not in text
    assert document["total"]["expected_default"] == "120.010000"
    assert document["bands"][0] == {
        "band": "A",
        "customers": 2,
        "exposure": "4000.50",
        "avg_pd_12m": "0.0150",
        "expected_default": "70.010000",
    }
    assert "sintétic" in document["disclaimer"] and "ilustrativ" in document["disclaimer"]


def test_markdown_lists_all_bands_the_total_and_the_disclaimer() -> None:
    markdown = render_markdown(_build(SUMS, {("C", "A"): 1}))
    for band in "ABCDE":
        assert f"| {band} |" in markdown
    assert "| Total |" in markdown
    assert "4000.50" in markdown and "70.010000" in markdown
    assert "C" in markdown and "migração" in markdown.lower()
    assert "sintétic" in markdown and "ilustrativ" in markdown
