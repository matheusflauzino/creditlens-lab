import re
from datetime import date

from creditlens.batch.identity import execution_id, snapshot_fingerprint

PAIRS = [("cli-2", "dec-b"), ("cli-1", "dec-a"), ("cli-3", "dec-c")]


def test_fingerprint_is_a_sha256_and_ignores_order() -> None:
    fingerprint = snapshot_fingerprint(PAIRS)
    assert re.fullmatch(r"[0-9a-f]{64}", fingerprint)
    assert snapshot_fingerprint(reversed(PAIRS)) == fingerprint


def test_fingerprint_changes_when_a_decision_or_a_customer_changes() -> None:
    base = snapshot_fingerprint(PAIRS)
    assert snapshot_fingerprint([*PAIRS[:2], ("cli-3", "dec-X")]) != base
    assert snapshot_fingerprint([*PAIRS, ("cli-4", "dec-d")]) != base
    assert snapshot_fingerprint(PAIRS[:2]) != base


def test_empty_snapshot_has_a_stable_fingerprint() -> None:
    assert snapshot_fingerprint([]) == snapshot_fingerprint([])


def test_execution_id_follows_the_documented_format() -> None:
    fingerprint = snapshot_fingerprint(PAIRS)
    value = execution_id(date(2026, 12, 18), "scorecard-1.0.0", fingerprint)
    assert value == f"2026-12-18_scorecard-1.0.0_{fingerprint[:12]}"
    assert value == execution_id(date(2026, 12, 18), "scorecard-1.0.0", fingerprint)


def test_execution_id_changes_with_date_version_or_data() -> None:
    fingerprint = snapshot_fingerprint(PAIRS)
    base = execution_id(date(2026, 12, 18), "scorecard-1.0.0", fingerprint)
    assert execution_id(date(2026, 12, 19), "scorecard-1.0.0", fingerprint) != base
    assert execution_id(date(2026, 12, 18), "scorecard-1.1.0", fingerprint) != base
    assert (
        execution_id(date(2026, 12, 18), "scorecard-1.0.0", snapshot_fingerprint(PAIRS[:1])) != base
    )
