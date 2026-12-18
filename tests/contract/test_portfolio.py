from collections.abc import Callable
from typing import Any

import psycopg
from fastapi.testclient import TestClient

from creditlens.config import Settings
from tests.contract.test_traceability import validate

Post = Callable[[dict[str, Any]], Any]


def _rows(settings: Settings) -> int:
    with psycopg.connect(settings.postgres_dsn) as conn:
        row = conn.execute("SELECT count(*) FROM portfolio").fetchone()
    assert row is not None
    return int(row[0])


def test_position_reflects_the_evaluation(
    client: TestClient, post: Post, payload: dict[str, Any]
) -> None:
    created = post(payload).json()
    response = client.get("/v1/customers/cli-0001/portfolio")
    assert response.status_code == 200
    body = response.json()
    assert body["decision_id"] == created["decision_id"]
    assert body["proposal_id"] == created["proposal_id"]
    assert (body["score"], body["band"], body["pd_12m"]) == (632, "C", "0.0895")
    assert body["model_version"] == created["model_version"]
    assert body["input_hash"] == created["input_hash"]
    assert body["monthly_income"] == "3000.00" and body["total_debt"] == "40000.00"
    assert body["decided_at"] == created["evaluated_at"]
    validate(body, "PortfolioPosition")


def test_new_evaluation_replaces_the_position_without_duplicating(
    client: TestClient, post: Post, payload: dict[str, Any], settings: Settings
) -> None:
    post(payload)
    second = post({**payload, "past_defaults": 1, "total_debt": "10000.00"}).json()
    body = client.get("/v1/customers/cli-0001/portfolio").json()
    assert body["decision_id"] == second["decision_id"]
    assert body["total_debt"] == "10000.00"
    assert _rows(settings) == 1


def test_different_customers_get_different_rows(
    post: Post, payload: dict[str, Any], settings: Settings
) -> None:
    post(payload)
    post({**payload, "customer_id": "cli-0002"})
    assert _rows(settings) == 2


def test_unknown_customer_is_not_found(client: TestClient) -> None:
    response = client.get("/v1/customers/nunca-visto/portfolio")
    assert response.status_code == 404
    assert response.json()["errors"][0]["field"] == "customer_id"
    validate(response.json(), "Errors")


def test_malformed_customer_id_is_rejected(client: TestClient) -> None:
    response = client.get("/v1/customers/123.456.789-00/portfolio")
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "customer_id"
