from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import jsonschema
import yaml

Post = Callable[[dict[str, Any]], Any]
CONTRACT = Path(__file__).parents[2] / "specs/002-persistencia-auditoria/contracts/openapi.yaml"


def validate(instance: Any, schema_name: str) -> None:
    spec = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": spec["components"]}
    jsonschema.Draft202012Validator(schema).validate(instance)


def test_decision_matches_the_contract(post: Post, payload: dict[str, Any]) -> None:
    validate(post(payload).json(), "Decision")


def test_validation_error_matches_the_contract(post: Post, payload: dict[str, Any]) -> None:
    payload["cpf"] = "x"
    validate(post(payload).json(), "Errors")


def test_traceability_fields(post: Post, payload: dict[str, Any]) -> None:
    body = post(payload).json()
    assert UUID(body["decision_id"]).version == 4
    assert UUID(body["proposal_id"]).version == 4
    assert body["customer_id"] == "cli-0001"
    assert body["requester"] == "demo"
    assert body["model_version"] == "scorecard-1.0.0"
    moment = datetime.fromisoformat(body["evaluated_at"])
    assert moment.utcoffset() == timedelta(0)
    assert abs(datetime.now(UTC) - moment) < timedelta(minutes=1)


def test_each_evaluation_gets_its_own_decision_id(post: Post, payload: dict[str, Any]) -> None:
    assert post(payload).json()["decision_id"] != post(payload).json()["decision_id"]


def test_factors_for_quickstart_example(post: Post, payload: dict[str, Any]) -> None:
    factors = post(payload).json()["factors"]
    assert [f["code"] for f in factors] == ["LATE_PAYMENTS", "COMMITMENT", "SHORT_HISTORY"]
    assert all(f["description"] for f in factors)


def test_late_payments_appear_among_factors(post: Post, payload: dict[str, Any]) -> None:
    codes = [f["code"] for f in post(payload).json()["factors"]]
    assert "LATE_PAYMENTS" in codes


def test_open_default_is_the_first_factor(post: Post, payload: dict[str, Any]) -> None:
    payload["has_open_default"] = True
    assert post(payload).json()["factors"][0]["code"] == "OPEN_DEFAULT"
