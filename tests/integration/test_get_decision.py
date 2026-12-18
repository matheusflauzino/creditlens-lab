from decimal import Decimal
from uuid import uuid4

import pytest

from creditlens.storage.audit_store import AuditStore
from tests.factories import EXAMPLE, make_decision, make_proposal, with_data

pytestmark = pytest.mark.integration


def test_get_decision_returns_exactly_what_was_stored(audit: AuditStore) -> None:
    proposal = make_proposal()
    decision = make_decision(proposal)
    audit.insert_proposal(proposal)
    audit.insert_decision(decision)

    stored = audit.get_decision(decision.decision_id)
    assert stored == decision
    assert str(stored.pd_12m) == str(decision.pd_12m)


def test_get_proposal_returns_exactly_what_was_stored(audit: AuditStore) -> None:
    data = with_data(EXAMPLE, monthly_income=Decimal("1500.50"), total_debt=Decimal("0.10"))
    proposal = make_proposal(data=data)
    audit.insert_proposal(proposal)

    stored = audit.get_proposal(proposal.proposal_id)
    assert stored == proposal
    assert stored is not None
    assert str(stored.data.monthly_income) == "1500.50"
    assert str(stored.data.total_debt) == "0.10"


def test_missing_records_come_back_as_none(audit: AuditStore) -> None:
    assert audit.get_decision(uuid4()) is None
    assert audit.get_proposal(uuid4()) is None
