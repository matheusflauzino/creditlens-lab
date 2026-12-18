from collections.abc import Callable
from decimal import Decimal
from typing import Any

BANDS = {"A": (800, 1000), "B": (650, 799), "C": (500, 649), "D": (350, 499), "E": (0, 349)}
Post = Callable[[dict[str, Any]], Any]


def test_valid_proposal_is_recorded_and_answered_with_201(
    post: Post, payload: dict[str, Any]
) -> None:
    response = post(payload)
    assert response.status_code == 201
    body = response.json()
    assert 0 <= body["score"] <= 1000
    low, high = BANDS[body["band"]]
    assert low <= body["score"] <= high
    assert 0 <= Decimal(body["pd_12m"]) <= 1
    assert len(body["input_hash"]) == 64
    assert body["disclaimer"]
    assert body["customer_id"] == "cli-0001"
    assert body["proposal_id"] and body["decision_id"]
    assert response.headers["location"] == f"/v1/decisions/{body['decision_id']}"


def test_quickstart_example_values(post: Post, payload: dict[str, Any]) -> None:
    body = post(payload).json()
    assert (body["score"], body["band"], body["pd_12m"]) == (632, "C", "0.0895")


def test_same_data_gives_same_result_but_new_ids(post: Post, payload: dict[str, Any]) -> None:
    first, second = post(payload).json(), post(payload).json()
    for key in ("score", "band", "pd_12m", "input_hash", "factors"):
        assert first[key] == second[key]
    assert first["proposal_id"] != second["proposal_id"]
    assert first["decision_id"] != second["decision_id"]


def test_hash_ignores_requester_customer_and_money_notation(
    post: Post, payload: dict[str, Any]
) -> None:
    other = {**payload, "requester": "someone-else", "customer_id": "cli-9999"}
    other["monthly_income"] = "3000"
    assert post(other).json()["input_hash"] == post(payload).json()["input_hash"]


def test_more_debt_never_raises_the_score(post: Post, payload: dict[str, Any]) -> None:
    more_debt = {**payload, "total_debt": "90000.00"}
    assert post(more_debt).json()["score"] <= post(payload).json()["score"]


def test_open_default_is_band_e_regardless_of_income(post: Post, payload: dict[str, Any]) -> None:
    rich = {**payload, "monthly_income": "900000.00", "has_open_default": True}
    assert post(rich).json()["band"] == "E"
