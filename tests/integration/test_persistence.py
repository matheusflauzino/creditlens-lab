"""SC-002: os registros sobrevivem a uma nova instância do sistema."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from creditlens.api.app import create_app
from creditlens.config import Settings

pytestmark = pytest.mark.integration

BODY: dict[str, Any] = {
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


def _snapshot(settings: Settings) -> dict[str, list[dict[str, Any]]]:
    mongo: MongoClient[dict[str, Any]] = MongoClient(
        settings.mongo_url, tz_aware=True, uuidRepresentation="standard"
    )
    db = mongo[settings.mongo_db]
    return {
        name: sorted(db[name].find(), key=lambda d: str(d["_id"]))
        for name in ("proposals", "decisions")
    }


def test_records_are_untouched_after_the_application_restarts(settings: Settings) -> None:
    with TestClient(create_app(settings)) as first:
        responses = [first.post("/v1/evaluations", json=BODY) for _ in range(3)]
    assert all(r.status_code == 201 for r in responses)
    before = _snapshot(settings)
    assert len(before["proposals"]) == len(before["decisions"]) == 3

    with TestClient(create_app(settings)) as second:  # "reinício": app e clientes novos
        assert second.get("/health").status_code == 200
        second.post("/v1/evaluations", json=BODY)
    after = _snapshot(settings)

    for name in ("proposals", "decisions"):
        old_ids = {d["_id"] for d in before[name]}
        assert [d for d in after[name] if d["_id"] in old_ids] == before[name]
        assert len(after[name]) == 4
