from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from bson.decimal128 import Decimal128
from pymongo import MongoClient

from creditlens.config import Settings
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.errors import StorageUnavailable
from tests.factories import EXAMPLE, T0, make_decision, make_proposal, with_data

pytestmark = pytest.mark.integration


def _raw(settings: Settings) -> MongoClient[dict[str, Any]]:
    return MongoClient(settings.mongo_url, tz_aware=True, uuidRepresentation="standard")


def test_proposal_and_decision_are_stored_with_documented_types(
    audit: AuditStore, settings: Settings
) -> None:
    proposal = make_proposal()
    decision = make_decision(proposal)
    audit.insert_proposal(proposal)
    audit.insert_decision(decision)

    db = _raw(settings)[settings.mongo_db]
    stored_proposal = db["proposals"].find_one({"_id": proposal.proposal_id})
    stored_decision = db["decisions"].find_one({"_id": decision.decision_id})
    assert stored_proposal is not None and stored_decision is not None
    assert stored_proposal["customer_id"] == "cli-0001"
    assert stored_proposal["received_at"] == T0
    assert stored_proposal["input_hash"] == proposal.input_hash
    data = stored_proposal["data"]
    assert isinstance(data["monthly_income"], Decimal128)
    assert str(data["monthly_income"].to_decimal()) == "3000.00"
    assert stored_decision["proposal_id"] == proposal.proposal_id
    assert stored_decision["customer_id"] == "cli-0001"
    assert stored_decision["evaluated_at"] == T0
    assert isinstance(stored_decision["pd_12m"], Decimal128)
    assert stored_decision["factors"][0]["code"] == "LATE_PAYMENTS"


def test_decimal_trailing_zeros_survive_storage(audit: AuditStore, settings: Settings) -> None:
    data = with_data(EXAMPLE, monthly_income=Decimal("1500.50"), total_debt=Decimal("0.10"))
    proposal = make_proposal(data=data)
    decision = make_decision(proposal)
    audit.insert_proposal(proposal)
    audit.insert_decision(decision)
    db = _raw(settings)[settings.mongo_db]
    stored = db["decisions"].find_one({"_id": decision.decision_id})
    assert stored is not None
    assert str(stored["pd_12m"].to_decimal()) == str(decision.pd_12m)
    proposal_doc = db["proposals"].find_one({"_id": proposal.proposal_id})
    assert proposal_doc is not None
    assert str(proposal_doc["data"]["monthly_income"].to_decimal()) == "1500.50"
    assert str(proposal_doc["data"]["total_debt"].to_decimal()) == "0.10"


def test_timestamps_come_back_aware_and_in_milliseconds(
    audit: AuditStore, settings: Settings
) -> None:
    proposal = make_proposal(received_at=T0 + timedelta(milliseconds=7))
    audit.insert_proposal(proposal)
    stored = _raw(settings)[settings.mongo_db]["proposals"].find_one({"_id": proposal.proposal_id})
    assert stored is not None
    assert stored["received_at"].utcoffset() == timedelta(0)
    assert stored["received_at"] == proposal.received_at


def test_indexes_are_created_and_creation_is_idempotent(
    audit: AuditStore, settings: Settings
) -> None:
    audit.ensure_indexes()
    db = _raw(settings)[settings.mongo_db]
    decision_keys = [tuple(i["key"]) for i in db["decisions"].index_information().values()]
    assert (("proposal_id", 1), ("evaluated_at", 1), ("_id", 1)) in decision_keys
    assert (("customer_id", 1), ("evaluated_at", -1), ("_id", -1)) in decision_keys
    proposal_keys = [tuple(i["key"]) for i in db["proposals"].index_information().values()]
    assert (("customer_id", 1),) in proposal_keys


def test_inserting_the_same_id_twice_never_overwrites(
    audit: AuditStore, settings: Settings
) -> None:
    proposal = make_proposal()
    audit.insert_proposal(proposal)
    altered = make_proposal(proposal_id=proposal.proposal_id, requester="outra.pessoa")
    with pytest.raises(StorageUnavailable):
        audit.insert_proposal(altered)
    stored = _raw(settings)[settings.mongo_db]["proposals"].find_one({"_id": proposal.proposal_id})
    assert stored is not None and stored["requester"] == "tester"


def test_unreachable_mongodb_raises_storage_unavailable() -> None:
    store = AuditStore("mongodb://127.0.0.1:1", f"x{uuid4().hex[:6]}", timeout_ms=300)
    with pytest.raises(StorageUnavailable):
        store.insert_proposal(make_proposal())
