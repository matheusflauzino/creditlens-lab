from dataclasses import replace
from decimal import Decimal

from creditlens.scoring.hashing import input_hash
from creditlens.scoring.types import ProposalData


def test_hash_is_64_hex_chars(example: ProposalData) -> None:
    digest = input_hash(example)
    assert len(digest) == 64
    assert int(digest, 16) >= 0


def test_equivalent_money_notations_share_a_hash(example: ProposalData) -> None:
    other = replace(example, monthly_income=Decimal("3000"), total_debt=Decimal("40000.0"))
    assert input_hash(other) == input_hash(example)


def test_different_data_changes_the_hash(example: ProposalData) -> None:
    other = replace(example, past_defaults=1)
    assert input_hash(other) != input_hash(example)
