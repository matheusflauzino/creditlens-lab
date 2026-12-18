from typing import Any
from uuid import uuid4

import pytest
from bson.decimal128 import Decimal128
from pymongo import MongoClient

from creditlens.config import Settings
from creditlens.service import EvaluationService, IntegrityError, NotFoundError
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.portfolio_store import PortfolioStore
from tests.factories import EXAMPLE

pytestmark = pytest.mark.integration


def _db(settings: Settings) -> Any:
    client: MongoClient[dict[str, Any]] = MongoClient(
        settings.mongo_url, tz_aware=True, uuidRepresentation="standard"
    )
    return client[settings.mongo_db]


def test_reevaluation_adds_a_decision_and_keeps_the_previous_ones(
    audit: AuditStore, portfolio: PortfolioStore
) -> None:
    service = EvaluationService(audit, portfolio)
    first = service.evaluate_new(EXAMPLE, customer_id="cli-0001", requester="ana")
    second = service.reevaluate(first.proposal_id, requester="bruno")

    assert second.decision_id != first.decision_id
    assert second.proposal_id == first.proposal_id and second.requester == "bruno"
    assert (second.score, second.band, second.pd_12m) == (first.score, first.band, first.pd_12m)
    assert second.factors == first.factors and second.input_hash == first.input_hash
    assert second.evaluated_at >= first.evaluated_at

    history = audit.list_decisions(first.proposal_id)
    assert [d.decision_id for d in history] == [first.decision_id, second.decision_id]
    assert audit.get_decision(first.decision_id) == first  # intacta
    position = portfolio.get("cli-0001")
    assert position is not None and position.decision_id == second.decision_id


def test_unknown_proposal_is_not_found(audit: AuditStore, portfolio: PortfolioStore) -> None:
    with pytest.raises(NotFoundError) as info:
        EvaluationService(audit, portfolio).reevaluate(uuid4(), requester="ana")
    assert info.value.field == "proposal_id"


def test_tampered_proposal_is_refused_and_no_decision_is_created(
    audit: AuditStore, portfolio: PortfolioStore, settings: Settings
) -> None:
    service = EvaluationService(audit, portfolio)
    first = service.evaluate_new(EXAMPLE, customer_id="cli-0001", requester="ana")
    _db(settings)["proposals"].update_one(
        {"_id": first.proposal_id}, {"$set": {"data.monthly_income": Decimal128("9999.00")}}
    )

    with pytest.raises(IntegrityError):
        service.reevaluate(first.proposal_id, requester="bruno")
    assert len(audit.list_decisions(first.proposal_id)) == 1
