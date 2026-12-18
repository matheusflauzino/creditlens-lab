"""FR-005: nada altera nem apaga registros."""

from typing import Any

import pytest
from creditlens.storage.audit_store import AuditStore
from fastapi.testclient import TestClient

ALLOWED_PUBLIC_METHODS = {
    "close",
    "ensure_indexes",
    "from_settings",
    "get_decision",
    "get_proposal",
    "insert_decision",
    "insert_proposal",
    "latest_decisions_by_customer",
    "list_decisions",
}


def test_openapi_only_declares_get_and_post(client: TestClient) -> None:
    spec: dict[str, Any] = client.get("/openapi.json").json()
    for path, operations in spec["paths"].items():
        assert set(operations) <= {"get", "post"}, path


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_mutating_verbs_are_not_allowed_on_the_evaluation_route(
    client: TestClient, method: str
) -> None:
    response = client.request(method, "/v1/evaluations")
    assert response.status_code == 405


def test_audit_store_exposes_no_way_to_change_or_delete() -> None:
    public = {name for name in dir(AuditStore) if not name.startswith("_")}
    assert public <= ALLOWED_PUBLIC_METHODS, public - ALLOWED_PUBLIC_METHODS
