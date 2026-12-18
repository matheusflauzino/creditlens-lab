from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from creditlens.api.app import app

Payload = dict[str, Any]


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def payload() -> Payload:
    """Exemplo do quickstart.md (score 632, faixa C, PD 0.0895)."""
    return {
        "requester": "demo",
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
