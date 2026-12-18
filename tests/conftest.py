"""Bancos reais em contêiner (princípio V da constituição), compartilhados por toda a suíte.

As fixtures de sessão só sobem os contêineres quando algum teste as pede; `tests/unit` não usa
Docker.
"""

import uuid
from collections.abc import Iterator

import psycopg
import pytest
from testcontainers.community.mongodb import MongoDbContainer
from testcontainers.community.postgres import PostgresContainer

from creditlens.config import Settings

MONGO_IMAGE = "mongo:8.0"
POSTGRES_IMAGE = "postgres:18"


@pytest.fixture(scope="session")
def mongo_uri() -> Iterator[str]:
    with MongoDbContainer(MONGO_IMAGE) as container:
        yield container.get_connection_url()


@pytest.fixture(scope="session")
def postgres_dsn() -> Iterator[str]:
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as container:
        yield container.get_connection_url()


@pytest.fixture
def settings(mongo_uri: str, postgres_dsn: str) -> Iterator[Settings]:
    """Um banco MongoDB novo por teste; a tabela da carteira é esvaziada antes de cada um."""
    with psycopg.connect(postgres_dsn, autocommit=True) as conn:
        if _has_portfolio(conn):
            conn.execute("TRUNCATE portfolio")
    yield Settings(
        mongo_url=mongo_uri,
        mongo_db=f"creditlens_test_{uuid.uuid4().hex[:12]}",
        postgres_dsn=postgres_dsn,
        mongo_timeout_ms=3000,
    )


def _has_portfolio(conn: psycopg.Connection[tuple[object, ...]]) -> bool:
    row = conn.execute("SELECT to_regclass('public.portfolio')").fetchone()
    return row is not None and row[0] is not None
