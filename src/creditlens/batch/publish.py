"""Publicação do resultado: preparo, manifesto por último e troca de diretório.

O resultado de uma chave (data, versão) aparece por inteiro ou não aparece: tudo é escrito em
`.staging/`, e só então o diretório é movido para o destino com `os.replace`.
"""

import fcntl
import json
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from creditlens.batch.models import ExecutionRecord


class LockBusyError(RuntimeError):
    """Já existe uma execução em andamento para a mesma chave (data, versão)."""


def key_name(reference_date: date, model_version: str) -> str:
    return f"{reference_date.isoformat()}_{model_version}"


def key_dir(output_dir: Path, reference_date: date, model_version: str) -> Path:
    return (
        output_dir
        / f"reference_date={reference_date.isoformat()}"
        / f"model_version={model_version}"
    )


def new_staging(output_dir: Path, execution_id: str) -> Path:
    staging = output_dir / ".staging" / f"{execution_id}-{uuid4().hex[:8]}"
    staging.mkdir(parents=True)
    return staging


def _utc(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def record_to_json(record: ExecutionRecord) -> dict[str, Any]:
    return {
        "execution_id": record.execution_id,
        "reference_date": record.reference_date.isoformat(),
        "model_version": record.model_version,
        "snapshot_fingerprint": record.snapshot_fingerprint,
        "status": record.status,
        "started_at": _utc(record.started_at),
        "finished_at": _utc(record.finished_at),
        "rows_read": record.rows_read,
        "rows_written": record.rows_written,
        "rows_rejected": record.rows_rejected,
        "divergences": record.divergences,
        "rejections_by_reason": dict(sorted(record.rejections_by_reason.items())),
        "error": record.error,
    }


def write_json(path: Path, content: dict[str, Any]) -> None:
    path.write_text(json.dumps(content, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def write_manifest(staging: Path, record: ExecutionRecord) -> None:
    """Escrito por último: a existência do manifesto é o que torna o resultado válido."""
    write_json(staging / "manifest.json", record_to_json(record))


def swap_into_place(output_dir: Path, staging: Path, final: Path) -> None:
    """Troca o resultado da chave; o anterior só é apagado depois da troca dar certo."""
    final.parent.mkdir(parents=True, exist_ok=True)
    trash: Path | None = None
    if final.exists():
        trash = output_dir / ".trash" / f"{final.parent.name}-{final.name}-{uuid4().hex[:8]}"
        trash.parent.mkdir(parents=True, exist_ok=True)
        os.replace(final, trash)
    try:
        os.replace(staging, final)
    except BaseException:
        if trash is not None:
            os.replace(trash, final)
        raise
    if trash is not None:
        shutil.rmtree(trash, ignore_errors=True)


def discard(staging: Path) -> None:
    shutil.rmtree(staging, ignore_errors=True)


def is_valid_result(path: Path) -> bool:
    """Um resultado só vale se o manifesto existe (ele é o último arquivo escrito)."""
    return (path / "manifest.json").is_file()


@contextmanager
def key_lock(output_dir: Path, reference_date: date, model_version: str) -> Iterator[None]:
    """Trava local não bloqueante por chave; a segunda execução da mesma chave é recusada."""
    lock_dir = output_dir / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    handle = (lock_dir / f"{key_name(reference_date, model_version)}.lock").open("a")
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LockBusyError(
                f"já há uma execução em andamento para {reference_date.isoformat()} "
                f"e {model_version}"
            ) from None
        yield
    finally:
        handle.close()  # fechar o arquivo libera a trava


def recover_key(output_dir: Path, reference_date: date, model_version: str) -> None:
    """Limpa o que uma execução interrompida desta chave deixou (chamar com a trava em mãos)."""
    for stale in (output_dir / ".staging").glob(f"{key_name(reference_date, model_version)}_*"):
        shutil.rmtree(stale, ignore_errors=True)
    final = key_dir(output_dir, reference_date, model_version)
    for trashed in sorted((output_dir / ".trash").glob(f"{final.parent.name}-{final.name}-*")):
        if is_valid_result(trashed) and not is_valid_result(final):
            shutil.rmtree(final, ignore_errors=True)
            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(trashed, final)
        else:
            shutil.rmtree(trashed, ignore_errors=True)


def record_attempt(output_dir: Path, record: ExecutionRecord) -> None:
    """Uma linha em `runs/` por tentativa, de sucesso ou de falha; nunca é sobrescrita."""
    runs = output_dir / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    stamp = record.finished_at.strftime("%Y%m%dT%H%M%S%fZ")
    write_json(runs / f"{record.execution_id}_{stamp}.json", record_to_json(record))
