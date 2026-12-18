"""Registro auditável no MongoDB: só inserir e consultar; nada é alterado nem apagado."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any
from uuid import UUID

from bson.decimal128 import Decimal128
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from creditlens.config import Settings
from creditlens.records import DecisionRecord, ProposalRecord
from creditlens.scoring.types import Band, Factor, ProposalData
from creditlens.storage.errors import StorageUnavailable

Doc = dict[str, Any]


@contextmanager
def _guard() -> Iterator[None]:
    """Qualquer falha do driver (inclusive chave duplicada) vira StorageUnavailable."""
    try:
        yield
    except PyMongoError as exc:
        raise StorageUnavailable(f"MongoDB: {exc}") from exc


def _money(value: Decimal) -> Decimal128:
    return Decimal128(value)


def _proposal_to_doc(record: ProposalRecord) -> Doc:
    data = record.data
    return {
        "_id": record.proposal_id,
        "customer_id": record.customer_id,
        "requester": record.requester,
        "received_at": record.received_at,
        "input_hash": record.input_hash,
        "data": {
            "monthly_income": _money(data.monthly_income),
            "total_debt": _money(data.total_debt),
            "monthly_debt_payment": _money(data.monthly_debt_payment),
            "credit_history_months": data.credit_history_months,
            "late_payments_24m": data.late_payments_24m,
            "worst_delay_days_24m": data.worst_delay_days_24m,
            "past_defaults": data.past_defaults,
            "has_open_default": data.has_open_default,
        },
    }


def _decision_to_doc(record: DecisionRecord) -> Doc:
    return {
        "_id": record.decision_id,
        "proposal_id": record.proposal_id,
        "customer_id": record.customer_id,
        "requester": record.requester,
        "evaluated_at": record.evaluated_at,
        "model_version": record.model_version,
        "input_hash": record.input_hash,
        "score": record.score,
        "band": record.band.value,
        "pd_12m": _money(record.pd_12m),
        "factors": [{"code": f.code, "description": f.description} for f in record.factors],
    }


def _decimal(value: Decimal128) -> Decimal:
    return value.to_decimal()


def _doc_to_proposal(doc: Doc) -> ProposalRecord:
    data = doc["data"]
    return ProposalRecord(
        proposal_id=doc["_id"],
        customer_id=doc["customer_id"],
        requester=doc["requester"],
        received_at=doc["received_at"],
        input_hash=doc["input_hash"],
        data=ProposalData(
            monthly_income=_decimal(data["monthly_income"]),
            total_debt=_decimal(data["total_debt"]),
            monthly_debt_payment=_decimal(data["monthly_debt_payment"]),
            credit_history_months=data["credit_history_months"],
            late_payments_24m=data["late_payments_24m"],
            worst_delay_days_24m=data["worst_delay_days_24m"],
            past_defaults=data["past_defaults"],
            has_open_default=data["has_open_default"],
        ),
    )


def _doc_to_decision(doc: Doc) -> DecisionRecord:
    return DecisionRecord(
        decision_id=doc["_id"],
        proposal_id=doc["proposal_id"],
        customer_id=doc["customer_id"],
        requester=doc["requester"],
        evaluated_at=doc["evaluated_at"],
        model_version=doc["model_version"],
        input_hash=doc["input_hash"],
        score=doc["score"],
        band=Band(doc["band"]),
        pd_12m=_decimal(doc["pd_12m"]),
        factors=tuple(Factor(f["code"], f["description"]) for f in doc["factors"]),
    )


class AuditStore:
    def __init__(self, url: str, db_name: str, timeout_ms: int = 2000) -> None:
        # tz_aware: datas voltam com fuso; uuidRepresentation: sem isso o driver recusa UUID.
        self._client: MongoClient[Doc] = MongoClient(
            url,
            tz_aware=True,
            uuidRepresentation="standard",
            serverSelectionTimeoutMS=timeout_ms,
        )
        db = self._client[db_name]
        self._proposals: Collection[Doc] = db["proposals"]
        self._decisions: Collection[Doc] = db["decisions"]

    @classmethod
    def from_settings(cls, settings: Settings) -> "AuditStore":
        return cls(settings.mongo_url, settings.mongo_db, settings.mongo_timeout_ms)

    def close(self) -> None:
        self._client.close()

    def ensure_indexes(self) -> None:
        with _guard():
            self._proposals.create_index([("customer_id", 1)], name="proposals_by_customer")
            self._decisions.create_index(
                [("proposal_id", 1), ("evaluated_at", 1), ("_id", 1)], name="decisions_by_proposal"
            )
            self._decisions.create_index(
                [("customer_id", 1), ("evaluated_at", -1), ("_id", -1)],
                name="decisions_by_customer_latest",
            )

    def insert_proposal(self, record: ProposalRecord) -> None:
        with _guard():
            self._proposals.insert_one(_proposal_to_doc(record))

    def insert_decision(self, record: DecisionRecord) -> None:
        with _guard():
            self._decisions.insert_one(_decision_to_doc(record))

    def get_decision(self, decision_id: UUID) -> DecisionRecord | None:
        with _guard():
            doc = self._decisions.find_one({"_id": decision_id})
        return None if doc is None else _doc_to_decision(doc)

    def get_proposal(self, proposal_id: UUID) -> ProposalRecord | None:
        with _guard():
            doc = self._proposals.find_one({"_id": proposal_id})
        return None if doc is None else _doc_to_proposal(doc)

    def list_decisions(self, proposal_id: UUID) -> list[DecisionRecord]:
        """Decisões da proposta, da mais antiga para a mais recente (desempate pelo id)."""
        with _guard():
            docs = list(
                self._decisions.find({"proposal_id": proposal_id}).sort(
                    [("evaluated_at", 1), ("_id", 1)]
                )
            )
        return [_doc_to_decision(doc) for doc in docs]

    def latest_decisions_by_customer(self) -> Iterator[DecisionRecord]:
        """A decisão mais recente de cada cliente (desempate pelo id), para refazer a carteira."""
        pipeline: list[Doc] = [
            {"$sort": {"customer_id": 1, "evaluated_at": -1, "_id": -1}},
            {"$group": {"_id": "$customer_id", "latest": {"$first": "$$ROOT"}}},
        ]
        with _guard():
            docs = list(self._decisions.aggregate(pipeline, allowDiskUse=True))
        return iter([_doc_to_decision(doc["latest"]) for doc in docs])
