"""O job: lê a carteira, recalcula com o `evaluate()` da API e publica o resultado."""

import os
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import pyarrow as pa
from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from creditlens.batch import publish
from creditlens.batch.config import BatchSettings
from creditlens.batch.identity import execution_id
from creditlens.batch.models import Counts, ExecutionRecord
from creditlens.batch.report import BandSums, build_report, render_json, render_markdown
from creditlens.batch.validate import validate_row
from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.types import MODEL_VERSION, ProposalData

JDBC_PACKAGE = "org.postgresql:postgresql:42.7.15"

# Uma única consulta (sem particionar): o Postgres entrega um estado único da carteira.
PORTFOLIO_QUERY = (
    "select customer_id, decision_id::text as decision_id, model_version, score, band, pd_12m, "
    "monthly_income, total_debt, monthly_debt_payment, credit_history_months, late_payments_24m, "
    "worst_delay_days_24m, past_defaults, has_open_default, input_hash from portfolio"
)

# Saída do cálculo: o mesmo esquema em Arrow (worker) e em DDL do Spark (driver).
_ARROW_SCHEMA = pa.schema(
    [
        ("customer_id", pa.string()),
        ("model_version", pa.string()),
        ("score", pa.int32()),
        ("band", pa.string()),
        ("pd_12m", pa.decimal128(5, 4)),
        ("input_hash", pa.string()),
        ("exposure", pa.decimal128(14, 2)),
        ("expected_default", pa.decimal128(19, 6)),
        ("stored_model_version", pa.string()),
        ("stored_band", pa.string()),
        ("stored_score", pa.int32()),
        ("stored_pd_12m", pa.decimal128(5, 4)),
        ("stored_input_hash", pa.string()),
        ("status", pa.string()),
        ("reason", pa.string()),
    ]
)
_OUT_DDL = (
    "customer_id string, model_version string, score int, band string, pd_12m decimal(5,4), "
    "input_hash string, exposure decimal(14,2), expected_default decimal(19,6), "
    "stored_model_version string, stored_band string, stored_score int, "
    "stored_pd_12m decimal(5,4), stored_input_hash string, status string, reason string"
)
_RESULT_COLUMNS = [
    "customer_id",
    "model_version",
    "score",
    "band",
    "pd_12m",
    "input_hash",
    "exposure",
    "expected_default",
    "stored_model_version",
    "stored_band",
]


def build_spark(master: str = "local[*]", shuffle_partitions: int = 8) -> SparkSession:
    # Os workers Python precisam ser o mesmo interpretador (e o mesmo ambiente) do driver.
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    session = (
        SparkSession.builder.master(master)
        .appName("creditlens-batch")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.ui.enabled", "false")
        .config("spark.jars.packages", JDBC_PACKAGE)
        .getOrCreate()
    )
    session.sparkContext.setLogLevel("WARN")
    return session


def _evaluate_row(row: dict[str, Any]) -> dict[str, Any]:
    stored = {
        "stored_model_version": row["model_version"],
        "stored_band": row["band"],
        "stored_score": row["score"],
        "stored_pd_12m": row["pd_12m"],
        "stored_input_hash": row["input_hash"],
    }
    data = ProposalData(
        monthly_income=row["monthly_income"],
        total_debt=row["total_debt"],
        monthly_debt_payment=row["monthly_debt_payment"],
        credit_history_months=row["credit_history_months"],
        late_payments_24m=row["late_payments_24m"],
        worst_delay_days_24m=row["worst_delay_days_24m"],
        past_defaults=row["past_defaults"],
        has_open_default=row["has_open_default"],
    )
    reason = validate_row(data)
    if reason is not None:
        empty: dict[str, Any] = dict.fromkeys(
            ("model_version", "score", "band", "pd_12m", "input_hash", "exposure"), None
        )
        return {
            "customer_id": row["customer_id"],
            **empty,
            "expected_default": None,
            **stored,
            "status": "rejected",
            "reason": reason,
        }
    result = evaluate(data)  # a mesma função da API
    return {
        "customer_id": row["customer_id"],
        "model_version": result.model_version,
        "score": result.score,
        "band": result.band.value,
        "pd_12m": result.pd_12m,
        "input_hash": result.input_hash,
        "exposure": data.total_debt,
        "expected_default": result.pd_12m * data.total_debt,  # decimal exato, 6 casas
        **stored,
        "status": "ok",
        "reason": None,
    }


def evaluate_batches(batches: Iterable[pa.RecordBatch]) -> Iterator[pa.RecordBatch]:
    """Roda no worker: recebe lotes Arrow da carteira e devolve lotes Arrow com o resultado."""
    for batch in batches:
        rows = [_evaluate_row(row) for row in batch.to_pylist()]
        yield pa.RecordBatch.from_pylist(rows, schema=_ARROW_SCHEMA)


def read_portfolio(spark: SparkSession, settings: BatchSettings) -> DataFrame:
    return (
        spark.read.format("jdbc")
        .option("url", settings.jdbc_url)
        .option("query", PORTFOLIO_QUERY)
        .option("user", settings.jdbc_user)
        .option("password", settings.jdbc_password)
        .option("driver", "org.postgresql.Driver")
        .load()
    )


def _fingerprint(portfolio: DataFrame) -> str:
    lines = F.sort_array(F.collect_list(F.concat_ws(":", "customer_id", "decision_id")))
    row = portfolio.agg(F.sha2(F.concat_ws("\n", lines), 256).alias("fp")).first()
    assert row is not None
    return str(row["fp"])


@dataclass
class _Progress:
    """O que já se sabe da execução, para registrar bem uma falha no meio."""

    execution_id: str | None = None
    fingerprint: str | None = None
    rows_read: int = 0


def run_batch(
    settings: BatchSettings, reference_date: date, spark: SparkSession | None = None
) -> ExecutionRecord:
    """Executa o lote para uma data de referência e publica o resultado da chave (data, versão).

    Levanta `LockBusyError` se a mesma chave já está rodando. Qualquer outra falha é registrada
    em `runs/` e relançada, com o resultado anterior da chave intacto.
    """
    out = settings.output_dir
    with publish.key_lock(out, reference_date, MODEL_VERSION):
        publish.recover_key(out, reference_date, MODEL_VERSION)
        started_at = datetime.now(UTC)
        progress = _Progress()
        try:
            record = _execute(settings, reference_date, spark, started_at, progress)
        except Exception as exc:
            publish.record_attempt(
                out,
                ExecutionRecord(
                    execution_id=progress.execution_id
                    or f"{reference_date.isoformat()}_{MODEL_VERSION}_unknown",
                    reference_date=reference_date,
                    model_version=MODEL_VERSION,
                    snapshot_fingerprint=progress.fingerprint,
                    status="failure",
                    started_at=started_at,
                    finished_at=datetime.now(UTC),
                    rows_read=progress.rows_read,
                    rows_written=0,
                    rows_rejected=0,
                    divergences=0,
                    rejections_by_reason={},
                    error=str(exc).splitlines()[0] if str(exc) else type(exc).__name__,
                ),
            )
            raise
        publish.record_attempt(out, record)
        return record


def _execute(
    settings: BatchSettings,
    reference_date: date,
    spark: SparkSession | None,
    started_at: datetime,
    progress: _Progress,
) -> ExecutionRecord:
    session = spark if spark is not None else build_spark()
    portfolio = read_portfolio(session, settings).persist(StorageLevel.MEMORY_AND_DISK)
    try:
        # Materializa a fotografia uma vez: tudo abaixo parte dela, não de novas leituras do banco.
        progress.rows_read = portfolio.count()
        progress.fingerprint = _fingerprint(portfolio)
        progress.execution_id = execution_id(reference_date, MODEL_VERSION, progress.fingerprint)
        evaluated = portfolio.mapInArrow(evaluate_batches, _OUT_DDL).persist(
            StorageLevel.MEMORY_AND_DISK
        )
        try:
            return _publish(
                settings,
                reference_date,
                evaluated,
                progress.execution_id,
                progress.fingerprint,
                progress.rows_read,
                started_at,
            )
        finally:
            evaluated.unpersist()
    finally:
        portfolio.unpersist()
        if spark is None:
            session.stop()


def _band_sums(evaluated: DataFrame) -> dict[str, BandSums]:
    rows = (
        evaluated.filter(F.col("status") == "ok")
        .groupBy("band")
        .agg(
            F.count("*").alias("customers"),
            F.sum("exposure").alias("exposure"),
            F.sum("pd_12m").alias("pd_sum"),
            F.sum("expected_default").alias("expected_default"),
        )
        .collect()
    )
    return {
        r["band"]: BandSums(r["customers"], r["exposure"], r["pd_sum"], r["expected_default"])
        for r in rows
    }


def _migration(evaluated: DataFrame) -> dict[tuple[str, str], int]:
    """Quem mudou de faixa, entre as linhas gravadas com outra versão do modelo."""
    rows = (
        evaluated.filter(
            (F.col("status") == "ok")
            & (F.col("stored_model_version") != F.col("model_version"))
            & (F.col("stored_band") != F.col("band"))
        )
        .groupBy("stored_band", "band")
        .count()
        .collect()
    )
    return {(r["stored_band"], r["band"]): r["count"] for r in rows}


def _divergences(evaluated: DataFrame) -> DataFrame:
    """Linhas gravadas com a mesma versão do modelo cujo valor recalculado difere do gravado."""
    differs = {
        "score": F.col("score") != F.col("stored_score"),
        "band": F.col("band") != F.col("stored_band"),
        "pd_12m": F.col("pd_12m") != F.col("stored_pd_12m"),
        "input_hash": F.col("input_hash") != F.col("stored_input_hash"),
    }
    any_difference = F.lit(False)
    for condition in differs.values():
        any_difference = any_difference | condition
    fields = F.concat_ws(",", *[F.when(cond, F.lit(name)) for name, cond in differs.items()])
    return evaluated.filter(
        (F.col("status") == "ok")
        & (F.col("stored_model_version") == F.col("model_version"))
        & any_difference
    ).select(
        "customer_id",
        fields.alias("fields"),
        "stored_score",
        "score",
        "stored_band",
        "band",
        "stored_pd_12m",
        "pd_12m",
        "stored_input_hash",
        "input_hash",
    )


def _tagged(frame: DataFrame, exec_id: str, reference_date: date) -> DataFrame:
    """Acrescenta execução e data, e deixa o arquivo determinístico: uma partição, ordenada."""
    return (
        frame.select(
            F.lit(exec_id).alias("execution_id"), F.lit(reference_date).alias("reference_date"), "*"
        )
        .repartition(1)
        .sortWithinPartitions("customer_id")
    )


def _publish(
    settings: BatchSettings,
    reference_date: date,
    evaluated: DataFrame,
    exec_id: str,
    fingerprint: str,
    rows_read: int,
    started_at: datetime,
) -> ExecutionRecord:
    staging = publish.new_staging(settings.output_dir, exec_id)
    try:
        ok = F.col("status") == "ok"
        _tagged(
            evaluated.filter(ok).select(*_RESULT_COLUMNS), exec_id, reference_date
        ).write.parquet(str(staging / "results"))
        rejected = evaluated.filter(~ok).select("customer_id", "reason")
        _tagged(rejected, exec_id, reference_date).write.parquet(str(staging / "rejections"))
        divergent = _divergences(evaluated)
        _tagged(divergent, exec_id, reference_date).write.parquet(str(staging / "divergences"))

        counts = {r["status"]: r["count"] for r in evaluated.groupBy("status").count().collect()}
        written, rejected_count = int(counts.get("ok", 0)), int(counts.get("rejected", 0))
        divergences = divergent.count()
        by_reason = {r["reason"]: r["count"] for r in rejected.groupBy("reason").count().collect()}
        report = build_report(
            execution_id=exec_id,
            reference_date=reference_date,
            model_version=MODEL_VERSION,
            fingerprint=fingerprint,
            counts=Counts(
                rows_read=rows_read,
                rows_written=written,
                rows_rejected=rejected_count,
                divergences=divergences,
            ),
            band_sums=_band_sums(evaluated),
            migration=_migration(evaluated),
        )
        (staging / "report.json").write_text(render_json(report))
        (staging / "report.md").write_text(render_markdown(report))
        record = ExecutionRecord(
            execution_id=exec_id,
            reference_date=reference_date,
            model_version=MODEL_VERSION,
            snapshot_fingerprint=fingerprint,
            status="success",
            started_at=started_at,
            finished_at=datetime.now(UTC),
            rows_read=rows_read,
            rows_written=written,
            rows_rejected=rejected_count,
            divergences=divergences,
            rejections_by_reason=by_reason,
            error=None,
        )
        publish.write_manifest(staging, record)
        if os.environ.get("BATCH_FAIL_AT") == "publish":  # só para testes e para o quickstart
            raise RuntimeError("falha injetada (BATCH_FAIL_AT=publish)")
        final = publish.key_dir(settings.output_dir, reference_date, MODEL_VERSION)
        publish.swap_into_place(settings.output_dir, staging, final)
        return record
    except BaseException:
        publish.discard(staging)
        raise
