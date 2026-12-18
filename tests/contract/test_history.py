from collections.abc import Callable
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from creditlens.config import Settings
from creditlens.storage.audit_store import AuditStore
from tests.contract.test_traceability import validate
from tests.factories import make_decision

Post = Callable[[dict[str, Any]], Any]


def test_history_lists_both_decisions_oldest_first(
    client: TestClient, post: Post, payload: dict[str, Any], settings: Settings
) -> None:
    first = post(payload).json()
    # a segunda decisão da mesma proposta entra direto pelo armazenamento (a reavaliação é a US4)
    audit = AuditStore.from_settings(settings)
    proposal = audit.get_proposal(UUID(first["proposal_id"]))
    assert proposal is not None
    later = make_decision(
        proposal,
        evaluated_at=proposal.received_at + timedelta(minutes=5),
        requester="outra.pessoa",
    )
    audit.insert_decision(later)

    response = client.get(f"/v1/proposals/{first['proposal_id']}/decisions")
    assert response.status_code == 200
    body = response.json()
    assert body["proposal_id"] == first["proposal_id"]
    assert body["customer_id"] == "cli-0001"
    assert [d["decision_id"] for d in body["decisions"]] == [
        first["decision_id"],
        str(later.decision_id),
    ]
    assert [d["requester"] for d in body["decisions"]] == ["demo", "outra.pessoa"]
    assert all(d["model_version"] and d["input_hash"] for d in body["decisions"])
    validate(body, "ProposalHistory")


def test_unknown_proposal_is_not_found(client: TestClient) -> None:
    response = client.get(f"/v1/proposals/{uuid4()}/decisions")
    assert response.status_code == 404
    assert response.json()["errors"][0]["field"] == "proposal_id"
    validate(response.json(), "Errors")


def test_malformed_identifier_is_rejected(client: TestClient) -> None:
    response = client.get("/v1/proposals/123/decisions")
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "proposal_id"
