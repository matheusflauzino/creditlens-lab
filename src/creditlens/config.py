"""Configuração lida do ambiente."""

import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    mongo_url: str
    mongo_db: str
    postgres_dsn: str
    mongo_timeout_ms: int = 2000

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Lê MONGO_URL, MONGO_DB e POSTGRES_DSN; falha listando o que estiver faltando."""
        source = os.environ if env is None else env
        missing = [
            name for name in ("MONGO_URL", "MONGO_DB", "POSTGRES_DSN") if not source.get(name)
        ]
        if missing:
            raise RuntimeError(f"variáveis de ambiente ausentes: {', '.join(missing)}")
        return cls(
            mongo_url=source["MONGO_URL"],
            mongo_db=source["MONGO_DB"],
            postgres_dsn=source["POSTGRES_DSN"],
        )
