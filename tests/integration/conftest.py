from collections.abc import Iterator

import pytest
from creditlens.storage.portfolio_store import PortfolioStore

from creditlens.config import Settings
from creditlens.storage.audit_store import AuditStore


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
