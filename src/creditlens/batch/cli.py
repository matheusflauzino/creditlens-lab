"""Linha de comando do lote: python -m creditlens.batch --reference-date YYYY-MM-DD."""

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from pyspark.sql import SparkSession

from creditlens.batch.config import BatchConfigError, BatchSettings
from creditlens.batch.job import run_batch
from creditlens.batch.publish import LockBusyError, key_dir


class UsageError(Exception):
    """Pedido recusado antes de começar (código de saída 2)."""


def parse_reference_date(text: str, today: date | None = None) -> date:
    try:
        value = date.fromisoformat(text)
    except ValueError as exc:
        raise UsageError(f"data de referência inválida: '{text}' (use AAAA-MM-DD)") from exc
    if value > (today or datetime.now(UTC).date()):
        raise UsageError(f"data de referência no futuro: {value.isoformat()}")
    return value


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    spark: SparkSession | None = None,
) -> int:
    """`spark` só é passado pelos testes, para reaproveitar uma sessão já aberta."""
    parser = argparse.ArgumentParser(
        prog="python -m creditlens.batch", description="Recalcula a carteira inteira"
    )
    parser.add_argument("--reference-date", required=True, help="AAAA-MM-DD, não futura (UTC)")
    parser.add_argument("--output-dir", type=Path, help="substitui BATCH_OUTPUT_DIR")
    args = parser.parse_args(argv)
    try:
        reference_date = parse_reference_date(args.reference_date)
        settings = BatchSettings.from_env(
            env if env is not None else os.environ, output_dir=args.output_dir
        )
    except (UsageError, BatchConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        record = run_batch(settings, reference_date, spark=spark)
    except LockBusyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        first_line = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        print(f"falha na execução: {first_line}", file=sys.stderr)
        return 1
    print(
        f"execução {record.execution_id}: lidas {record.rows_read}, gravadas "
        f"{record.rows_written}, rejeitadas {record.rows_rejected}, "
        f"divergências {record.divergences}"
    )
    if record.rows_written == 0:
        print("nenhuma linha válida para calcular nesta execução")
    report_path = key_dir(settings.output_dir, reference_date, record.model_version) / "report.json"
    total = json.loads(report_path.read_text())["total"]
    print(f"inadimplência esperada total: {total['expected_default']}")
    print(f"relatório em {report_path.parent}")
    return 0
