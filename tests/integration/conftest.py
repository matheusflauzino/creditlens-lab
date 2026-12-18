from collections.abc import Iterator
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from creditlens.batch.config import BatchSettings
from creditlens.batch.job import build_spark
from creditlens.config import Settings
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.portfolio_store import PortfolioStore


@pytest.fixture
def audit(settings: Settings) -> AuditStore:
    store = AuditStore.from_settings(settings)
    store.ensure_indexes()
    return store


@pytest.fixture
def portfolio(settings: Settings) -> Iterator[PortfolioStore]:
    store = PortfolioStore.from_settings(settings)
    store.open()
    store.ensure_schema()
    yield store
    store.close()


@pytest.fixture(scope="session")
def spark() -> Iterator[SparkSession]:
    """Sessão Spark local compartilhada (a partida custa alguns segundos)."""
    session = build_spark("local[2]", shuffle_partitions=4)
    yield session
    session.stop()


@pytest.fixture
def batch_settings(settings: Settings, tmp_path: Path) -> BatchSettings:
    """Configuração do lote apontando para o Postgres do contêiner e uma saída temporária."""
    return BatchSettings.from_env(
        {"POSTGRES_DSN": settings.postgres_dsn}, output_dir=tmp_path / "saida"
    )
