from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.contract.test_traceability import validate

Post = Callable[[dict[str, Any]], Any]


def test_get_returns_the_same_decision_plus_the_proposal(
    client: TestClient, post: Post, payload: dict[str, Any]
) -> None:
    created = post(payload).json()
    response = client.get(f"/v1/decisions/{created['decision_id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == created
    proposal = body["proposal"]
    assert proposal["proposal_id"] == created["proposal_id"]
    assert proposal["customer_id"] == "cli-0001"
    assert proposal["requester"] == "demo"
    assert proposal["input_hash"] == created["input_hash"]
    assert (proposal["monthly_income"], proposal["total_debt"]) == ("3000.00", "40000.00")
    assert proposal["monthly_debt_payment"] == "1500.00"
    assert proposal["credit_history_months"] == 24
    assert proposal["has_open_default"] is False
    validate(body, "DecisionDetail")


def test_unknown_decision_is_not_found(client: TestClient) -> None:
    response = client.get(f"/v1/decisions/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["errors"][0]["field"] == "decision_id"
    validate(response.json(), "Errors")


def test_malformed_identifier_is_rejected(client: TestClient) -> None:
    response = client.get("/v1/decisions/nao-e-um-uuid")
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "decision_id"
    validate(response.json(), "Errors")
