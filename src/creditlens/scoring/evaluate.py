"""Ponto de entrada único do cálculo, usado pela API e, depois, pelo batch."""

from creditlens.scoring.factors import select_factors
from creditlens.scoring.hashing import input_hash
from creditlens.scoring.model import band_for, compute
from creditlens.scoring.pd import pd_from_score
from creditlens.scoring.types import MODEL_VERSION, ProposalData, ScoreResult


def evaluate(data: ProposalData) -> ScoreResult:
    breakdown = compute(data)
    return ScoreResult(
        score=breakdown.score,
        band=band_for(breakdown.score),
        pd_12m=pd_from_score(breakdown.score),
        factors=select_factors(breakdown),
        model_version=MODEL_VERSION,
        input_hash=input_hash(data),
    )
