from collections.abc import Callable
from typing import Any

import pytest
from pymongo.database import Database

Post = Callable[[dict[str, Any]], Any]


def _fields(response: Any) -> dict[str, str]:
    return {e["field"]: e["reason"] for e in response.json()["errors"]}


def _assert_rejected(response: Any) -> None:
    assert response.status_code == 422
    assert "score" not in response.json()
    assert all(set(e) == {"field", "reason"} for e in response.json()["errors"])


def test_missing_field_is_named(post: Post, payload: dict[str, Any]) -> None:
    del payload["requester"]
    response = post(payload)
    _assert_rejected(response)
    assert _fields(response) == {"requester": "campo obrigatório"}


def test_all_problems_are_listed_together(post: Post, payload: dict[str, Any]) -> None:
    payload.update(monthly_income="0", past_defaults=-1, credit_history_months=961)
    response = post(payload)
    _assert_rejected(response)
    assert set(_fields(response)) == {"monthly_income", "past_defaults", "credit_history_months"}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("monthly_income", "0"),
        ("monthly_income", "-100.00"),
        ("total_debt", "-1.00"),
        ("monthly_debt_payment", "-1.00"),
        ("credit_history_months", -1),
        ("late_payments_24m", -1),
        ("worst_delay_days_24m", -1),
        ("past_defaults", -1),
        ("late_payments_24m", 1000),
        ("worst_delay_days_24m", 731),
        ("requester", ""),
        ("requester", "x" * 101),
    ],
)
def test_out_of_range_values_are_rejected(
    post: Post, payload: dict[str, Any], field: str, value: Any
) -> None:
    payload[field] = value
    response = post(payload)
    _assert_rejected(response)
    assert field in _fields(response)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("monthly_income", 3000.0),
        ("monthly_income", 3000),
        ("monthly_income", "1e3"),
        ("monthly_income", "3000.123"),
        ("monthly_income", "3.000,00"),
        ("total_debt", None),
        ("credit_history_months", "24"),
        ("credit_history_months", 24.5),
        ("late_payments_24m", True),
        ("has_open_default", "yes"),
        ("has_open_default", 1),
        ("requester", 123),
    ],
)
def test_wrong_types_are_rejected(
    post: Post, payload: dict[str, Any], field: str, value: Any
) -> None:
    payload[field] = value
    response = post(payload)
    _assert_rejected(response)
    assert field in _fields(response)


def test_payment_without_debt_is_inconsistent(post: Post, payload: dict[str, Any]) -> None:
    payload.update(total_debt="0.00", monthly_debt_payment="100.00")
    response = post(payload)
    _assert_rejected(response)
    assert "monthly_debt_payment" in _fields(response)


@pytest.mark.parametrize(("late", "worst"), [(0, 10), (0, 31), (2, 0), (2, 30)])
def test_incoherent_delay_history_is_rejected(
    post: Post, payload: dict[str, Any], late: int, worst: int
) -> None:
    payload.update(late_payments_24m=late, worst_delay_days_24m=worst)
    response = post(payload)
    _assert_rejected(response)
    assert "worst_delay_days_24m" in _fields(response)


@pytest.mark.parametrize("extra", ["name", "cpf", "document"])
def test_unexpected_fields_are_rejected(post: Post, payload: dict[str, Any], extra: str) -> None:
    payload[extra] = "x"
    response = post(payload)
    _assert_rejected(response)
    assert _fields(response) == {extra: "campo não previsto"}


def test_malformed_json_is_rejected(client: Any) -> None:
    response = client.post(
        "/v1/evaluations", content="{nope", headers={"content-type": "application/json"}
    )
    _assert_rejected(response)
    assert "body" in _fields(response)


def test_body_must_be_an_object(client: Any) -> None:
    response = client.post("/v1/evaluations", json=[1, 2])
    _assert_rejected(response)
    assert "body" in _fields(response)


def test_payment_above_income_is_accepted_as_high_risk(post: Post, payload: dict[str, Any]) -> None:
    payload.update(monthly_income="1000.00", monthly_debt_payment="1500.00")
    response = post(payload)
    assert response.status_code == 201
    assert response.json()["band"] in {"D", "E"}


def test_new_customer_without_history_is_evaluated(post: Post, payload: dict[str, Any]) -> None:
    payload.update(credit_history_months=0, late_payments_24m=0, worst_delay_days_24m=0)
    assert post(payload).status_code == 201


@pytest.mark.parametrize(
    "value",
    ["", "x" * 65, "123.456.789-00", "a/b", "com espaço", "açaí", 123, None],
)
def test_invalid_customer_id_is_rejected(post: Post, payload: dict[str, Any], value: Any) -> None:
    payload["customer_id"] = value
    response = post(payload)
    _assert_rejected(response)
    assert "customer_id" in _fields(response)


def test_missing_customer_id_is_named(post: Post, payload: dict[str, Any]) -> None:
    del payload["customer_id"]
    response = post(payload)
    _assert_rejected(response)
    assert _fields(response) == {"customer_id": "campo obrigatório"}


@pytest.mark.parametrize("customer_id", ["a", "cli-0001", "CLI_0001", "x" * 64])
def test_valid_customer_ids_are_accepted(
    post: Post, payload: dict[str, Any], customer_id: str
) -> None:
    payload["customer_id"] = customer_id
    assert post(payload).status_code == 201


def test_rejected_proposals_record_nothing(
    post: Post, payload: dict[str, Any], raw_db: Database[dict[str, Any]]
) -> None:
    payload["monthly_income"] = "0"
    assert post(payload).status_code == 422
    assert raw_db["proposals"].count_documents({}) == 0
    assert raw_db["decisions"].count_documents({}) == 0
