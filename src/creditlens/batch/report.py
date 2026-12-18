"""Relatório de inadimplência esperada (puro, sem Spark): decimais exatos de ponta a ponta."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from creditlens.batch.models import BandLine, Counts, Migration, Report

BANDS = ("A", "B", "C", "D", "E")
DISCLAIMER = "Dados sintéticos; resultado ilustrativo, sem valor para decisão real de crédito."

_MONEY = Decimal("0.01")
_PD = Decimal("0.0001")
_EXPECTED = Decimal("0.000001")
_PD_UNITS = 10_000


@dataclass(frozen=True, slots=True)
class BandSums:
    """Somas de uma faixa, como saem da agregação do Spark."""

    customers: int
    exposure: Decimal
    pd_sum: Decimal
    expected_default: Decimal


def _average_pd(pd_sum: Decimal, customers: int) -> Decimal:
    """PD média com 4 casas, meio para cima, em aritmética inteira (sem erro de arredondamento)."""
    if customers == 0:
        return Decimal("0.0000")
    units = int(pd_sum * _PD_UNITS)
    rounded = (2 * units + customers) // (2 * customers)
    return (Decimal(rounded) / _PD_UNITS).quantize(_PD)


def _line(band: str | None, sums: BandSums) -> BandLine:
    return BandLine(
        band=band,
        customers=sums.customers,
        exposure=sums.exposure.quantize(_MONEY),
        avg_pd_12m=_average_pd(sums.pd_sum, sums.customers),
        expected_default=sums.expected_default.quantize(_EXPECTED),
    )


def build_report(
    *,
    execution_id: str,
    reference_date: date,
    model_version: str,
    fingerprint: str,
    counts: Counts,
    band_sums: Mapping[str, BandSums],
    migration: Mapping[tuple[str, str], int],
) -> Report:
    zero = BandSums(0, Decimal(0), Decimal(0), Decimal(0))
    sums = {band: band_sums.get(band, zero) for band in BANDS}
    total = BandSums(
        customers=sum(s.customers for s in sums.values()),
        exposure=sum((s.exposure for s in sums.values()), Decimal(0)),
        pd_sum=sum((s.pd_sum for s in sums.values()), Decimal(0)),
        expected_default=sum((s.expected_default for s in sums.values()), Decimal(0)),
    )
    return Report(
        execution_id=execution_id,
        reference_date=reference_date,
        model_version=model_version,
        snapshot_fingerprint=fingerprint,
        counts=counts,
        bands=tuple(_line(band, sums[band]) for band in BANDS),
        total=_line(None, total),
        migration=tuple(
            Migration(from_band, to_band, count)
            for (from_band, to_band), count in sorted(migration.items())
        ),
        disclaimer=DISCLAIMER,
    )


def _line_json(line: BandLine) -> dict[str, Any]:
    content: dict[str, Any] = {
        "customers": line.customers,
        "exposure": format(line.exposure, "f"),
        "avg_pd_12m": format(line.avg_pd_12m, "f"),
        "expected_default": format(line.expected_default, "f"),
    }
    if line.band is not None:
        content["band"] = line.band
    return content


def report_to_dict(report: Report) -> dict[str, Any]:
    return {
        "execution_id": report.execution_id,
        "reference_date": report.reference_date.isoformat(),
        "model_version": report.model_version,
        "snapshot_fingerprint": report.snapshot_fingerprint,
        "counts": {
            "rows_read": report.counts.rows_read,
            "rows_written": report.counts.rows_written,
            "rows_rejected": report.counts.rows_rejected,
            "divergences": report.counts.divergences,
        },
        "bands": [_line_json(line) for line in report.bands],
        "total": _line_json(report.total),
        "migration": [
            {"from_band": m.from_band, "to_band": m.to_band, "customers": m.customers}
            for m in report.migration
        ],
        "disclaimer": report.disclaimer,
    }


def render_json(report: Report) -> str:
    """Determinístico: chaves ordenadas e nenhum horário."""
    return json.dumps(report_to_dict(report), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_markdown(report: Report) -> str:
    lines = [
        f"# Inadimplência esperada, {report.reference_date.isoformat()}",
        "",
        f"Execução `{report.execution_id}`, modelo `{report.model_version}`.",
        "",
        f"> {report.disclaimer}",
        "",
        "| Faixa | Clientes | Exposição | PD média 12m | Inadimplência esperada |",
        "|---|---:|---:|---:|---:|",
    ]
    for line in (*report.bands, report.total):
        name = line.band if line.band is not None else "Total"
        lines.append(
            f"| {name} | {line.customers} | {line.exposure:f} | {line.avg_pd_12m:f} "
            f"| {line.expected_default:f} |"
        )
    c = report.counts
    if c.rows_written == 0:
        lines += ["", "Nenhuma linha válida para calcular nesta execução."]
    lines += [
        "",
        f"Linhas lidas {c.rows_read}, gravadas {c.rows_written}, rejeitadas {c.rows_rejected}, "
        f"divergências contra a carteira {c.divergences}.",
        "",
        "## Migração de faixas",
        "",
    ]
    if report.migration:
        lines += ["| De | Para | Clientes |", "|---|---|---:|"]
        lines += [f"| {m.from_band} | {m.to_band} | {m.customers} |" for m in report.migration]
    else:
        lines.append("Nenhum cliente mudou de faixa por troca de versão do modelo.")
    return "\n".join(lines) + "\n"
