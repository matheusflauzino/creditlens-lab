from datetime import timedelta
from uuid import UUID

import pytest

from creditlens.storage.audit_store import AuditStore
from tests.factories import T0, make_decision, make_proposal

pytestmark = pytest.mark.integration


def test_decisions_come_oldest_first(audit: AuditStore) -> None:
    proposal = make_proposal()
    audit.insert_proposal(proposal)
    late = make_decision(proposal, evaluated_at=T0 + timedelta(seconds=5), requester="depois")
    early = make_decision(proposal, evaluated_at=T0, requester="antes")
    middle = make_decision(proposal, evaluated_at=T0 + timedelta(seconds=2), requester="meio")
    for record in (late, early, middle):  # inserção fora de ordem de propósito
        audit.insert_decision(record)

    assert [d.requester for d in audit.list_decisions(proposal.proposal_id)] == [
        "antes",
        "meio",
        "depois",
    ]


def test_equal_timestamps_are_ordered_by_decision_id(audit: AuditStore) -> None:
    proposal = make_proposal()
    audit.insert_proposal(proposal)
    ids = [
        UUID("00000000-0000-4000-8000-00000000000b"),
        UUID("00000000-0000-4000-8000-00000000000a"),
        UUID("00000000-0000-4000-8000-00000000000c"),
    ]
    for decision_id in ids:
        audit.insert_decision(make_decision(proposal, decision_id=decision_id, evaluated_at=T0))

    listed = [d.decision_id for d in audit.list_decisions(proposal.proposal_id)]
    assert listed == sorted(ids)


def test_only_the_requested_proposals_decisions_are_listed(audit: AuditStore) -> None:
    mine, other = make_proposal(), make_proposal(customer_id="cli-0002")
    for proposal in (mine, other):
        audit.insert_proposal(proposal)
        audit.insert_decision(make_decision(proposal))
    assert [d.proposal_id for d in audit.list_decisions(mine.proposal_id)] == [mine.proposal_id]


def test_proposal_without_decisions_has_an_empty_history(audit: AuditStore) -> None:
    proposal = make_proposal()
    audit.insert_proposal(proposal)
    assert audit.list_decisions(proposal.proposal_id) == []
