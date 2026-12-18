from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from tests.contract.test_traceability import validate

Post = Callable[[dict[str, Any]], Any]


def test_reevaluation_creates_a_second_decision(
    client: TestClient, post: Post, payload: dict[str, Any]
) -> None:
    first = post(payload).json()
    response = client.post(
        f"/v1/proposals/{first['proposal_id']}/evaluations", json={"requester": "outra.pessoa"}
    )
    assert response.status_code == 201
    second = response.json()
    assert response.headers["location"] == f"/v1/decisions/{second['decision_id']}"
    assert second["proposal_id"] == first["proposal_id"]
    assert second["decision_id"] != first["decision_id"]
    assert second["requester"] == "outra.pessoa"
    assert (second["score"], second["band"], second["input_hash"]) == (
        first["score"],
        first["band"],
        first["input_hash"],
    )
    validate(second, "Decision")

    history = client.get(f"/v1/proposals/{first['proposal_id']}/decisions").json()
    assert [d["decision_id"] for d in history["decisions"]] == [
        first["decision_id"],
        second["decision_id"],
    ]


def test_unknown_proposal_is_not_found(client: TestClient) -> None:
    response = client.post(f"/v1/proposals/{uuid4()}/evaluations", json={"requester": "ana"})
    assert response.status_code == 404
    assert response.json()["errors"][0]["field"] == "proposal_id"


def test_requester_is_required_and_extra_fields_are_refused(
    client: TestClient, post: Post, payload: dict[str, Any]
) -> None:
    proposal_id = post(payload).json()["proposal_id"]
    missing = client.post(f"/v1/proposals/{proposal_id}/evaluations", json={})
    assert missing.status_code == 422
    assert missing.json()["errors"][0]["field"] == "requester"
    extra = client.post(
        f"/v1/proposals/{proposal_id}/evaluations", json={"requester": "a", "monthly_income": "1"}
    )
    assert extra.status_code == 422
    assert extra.json()["errors"][0]["field"] == "monthly_income"
