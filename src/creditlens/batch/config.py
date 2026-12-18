"""Configuração do lote, lida do ambiente (nada sensível vai para o repositório)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit


class BatchConfigError(RuntimeError):
    """Configuração ausente ou inutilizável."""


@dataclass(frozen=True, slots=True)
class BatchSettings:
    jdbc_url: str
    jdbc_user: str
    jdbc_password: str = field(repr=False)
    output_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str], output_dir: Path | None = None) -> "BatchSettings":
        dsn = env.get("POSTGRES_DSN")
        if not dsn:
            raise BatchConfigError("variável POSTGRES_DSN ausente (veja .env.example)")
        parts = urlsplit(dsn)
        database = parts.path.lstrip("/")
        if parts.scheme not in ("postgresql", "postgres") or not (
            parts.hostname and parts.username and database
        ):
            raise BatchConfigError(
                "POSTGRES_DSN inválida: use postgresql://usuario:senha@host:porta/banco"
            )
        return cls(
            jdbc_url=f"jdbc:postgresql://{parts.hostname}:{parts.port or 5432}/{database}",
            jdbc_user=unquote(parts.username),
            jdbc_password=unquote(parts.password or ""),
            output_dir=output_dir or Path(env.get("BATCH_OUTPUT_DIR", "./data/batch")),
        )
