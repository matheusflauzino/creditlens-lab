from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from creditlens.storage.portfolio_store import PortfolioStore
from pymongo import MongoClient
from pymongo.database import Database

from creditlens.config import Settings
from creditlens.records import DecisionRecord
from creditlens.service import EvaluationService
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.errors import StorageUnavailable
from tests.factories import EXAMPLE

pytestmark = pytest.mark.integration


def _raw_db(settings: Settings) -> Database[dict[str, Any]]:
    client: MongoClient[dict[str, Any]] = MongoClient(
        settings.mongo_url, tz_aware=True, uuidRepresentation="standard"
    )
    return client[settings.mongo_db]


def test_evaluate_new_records_proposal_and_decision(
    audit: AuditStore, portfolio: PortfolioStore, settings: Settings
) -> None:
    service = EvaluationService(audit, portfolio)
    decision = service.evaluate_new(EXAMPLE, customer_id="cli-0001", requester="analista")

    assert (decision.score, decision.band.value, str(decision.pd_12m)) == (632, "C", "0.0895")
    assert decision.requester == "analista" and decision.customer_id == "cli-0001"
    assert decision.evaluated_at.utcoffset() == timedelta(0)
    assert decision.evaluated_at.microsecond % 1000 == 0

    db = _raw_db(settings)
    proposal_doc = db["proposals"].find_one({"_id": decision.proposal_id})
    decision_doc = db["decisions"].find_one({"_id": decision.decision_id})
    assert proposal_doc is not None and decision_doc is not None
    assert proposal_doc["input_hash"] == decision.input_hash == decision_doc["input_hash"]
    assert proposal_doc["requester"] == "analista"
    assert decision_doc["score"] == 632 and decision_doc["model_version"] == decision.model_version
    assert proposal_doc["received_at"] == decision.evaluated_at


def test_each_submission_creates_a_new_proposal(
    audit: AuditStore, portfolio: PortfolioStore, settings: Settings
) -> None:
    service = EvaluationService(audit, portfolio)
    first = service.evaluate_new(EXAMPLE, customer_id="cli-0001", requester="a")
    second = service.evaluate_new(EXAMPLE, customer_id="cli-0001", requester="a")
    assert first.proposal_id != second.proposal_id
    assert first.input_hash == second.input_hash
    assert _raw_db(settings)["proposals"].count_documents({}) == 2


def test_unreachable_mongodb_returns_no_decision(portfolio: PortfolioStore) -> None:
    dead = AuditStore("mongodb://127.0.0.1:1", f"x{uuid4().hex[:6]}", timeout_ms=300)
    with pytest.raises(StorageUnavailable):
        EvaluationService(dead, portfolio).evaluate_new(
            EXAMPLE, customer_id="cli-0001", requester="a"
        )


class _DecisionWriteFails(AuditStore):
    def insert_decision(self, record: DecisionRecord) -> None:
        raise StorageUnavailable("falha injetada")


def test_decision_failure_after_proposal_leaves_only_an_orphan_proposal(
    settings: Settings, portfolio: PortfolioStore
) -> None:
    store = _DecisionWriteFails.from_settings(settings)
    store.ensure_indexes()
    with pytest.raises(StorageUnavailable):
        EvaluationService(store, portfolio).evaluate_new(
            EXAMPLE, customer_id="cli-0001", requester="a"
        )
    db = _raw_db(settings)
    assert db["decisions"].count_documents({}) == 0
    assert db["proposals"].count_documents({}) == 1
