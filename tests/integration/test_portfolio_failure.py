"""Falha da carteira não invalida a decisão já registrada (spec, Edge Cases)."""

import logging
from typing import Any

import pytest
from creditlens.storage.portfolio_store import PortfolioStore
from pymongo import MongoClient

from creditlens.config import Settings
from creditlens.service import EvaluationService
from creditlens.storage.audit_store import AuditStore
from tests.factories import EXAMPLE, with_data

pytestmark = pytest.mark.integration


def test_decision_is_returned_and_recorded_when_the_portfolio_is_down(
    audit: AuditStore,
    portfolio: PortfolioStore,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    dead = PortfolioStore("postgresql://u:p@127.0.0.1:1/db", timeout=0.5)
    dead.open()
    try:
        with caplog.at_level(logging.WARNING, logger="creditlens.service"):
            decision = EvaluationService(audit, dead).evaluate_new(
                EXAMPLE, customer_id="cli-0001", requester="a"
            )
    finally:
        dead.close()

    assert decision.score == 632
    assert any("carteira" in r.getMessage() for r in caplog.records)
    mongo: MongoClient[dict[str, Any]] = MongoClient(
        settings.mongo_url, tz_aware=True, uuidRepresentation="standard"
    )
    assert mongo[settings.mongo_db]["decisions"].count_documents({"_id": decision.decision_id}) == 1
    assert portfolio.get("cli-0001") is None  # a carteira ficou desatualizada

    healthy = EvaluationService(audit, portfolio)
    later = healthy.evaluate_new(
        with_data(EXAMPLE, past_defaults=1), customer_id="cli-0001", requester="a"
    )
    position = portfolio.get("cli-0001")
    assert position is not None and position.decision_id == later.decision_id
