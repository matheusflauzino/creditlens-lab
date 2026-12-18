from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.database import Database

from creditlens.api.app import create_app
from creditlens.config import Settings

Payload = dict[str, Any]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """App novo sobre bancos reais; `with` roda o lifespan (índices e esquema)."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def raw_db(settings: Settings) -> Database[dict[str, Any]]:
    mongo: MongoClient[dict[str, Any]] = MongoClient(
        settings.mongo_url, tz_aware=True, uuidRepresentation="standard"
    )
    return mongo[settings.mongo_db]


@pytest.fixture
def payload() -> Payload:
    """Exemplo do quickstart.md (score 632, faixa C, PD 0.0895)."""
    return {
        "requester": "demo",
        "customer_id": "cli-0001",
        "monthly_income": "3000.00",
        "total_debt": "40000.00",
        "monthly_debt_payment": "1500.00",
        "credit_history_months": 24,
        "late_payments_24m": 2,
        "worst_delay_days_24m": 45,
        "past_defaults": 0,
        "has_open_default": False,
    }


@pytest.fixture
def post(client: TestClient) -> Callable[[Payload], Any]:
    return lambda body: client.post("/v1/evaluations", json=body)
