"""Aplicação FastAPI do CreditLens."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import Body, FastAPI
from fastapi.exceptions import RequestValidationError

from creditlens.api.errors import validation_error_handler
from creditlens.api.examples import PROPOSAL_EXAMPLES
from creditlens.api.schemas import Decision, FactorOut, Proposal
from creditlens.scoring.evaluate import evaluate

DISCLAIMER = (
    "Resultado ilustrativo, calculado com dados fictícios; não serve para decisão real de crédito."
)


def create_app() -> FastAPI:
    application = FastAPI(
        title="CreditLens Scoring API",
        version="1.0.0",
        description="API fictícia de scoring de crédito. Resultados ilustrativos.",
    )

    # A supressão abaixo é necessária: o Starlette tipa o tratador como
    # Callable[[Request, Exception]], mas ele só recebe RequestValidationError.
    application.add_exception_handler(
        RequestValidationError,
        validation_error_handler,  # type: ignore[arg-type]
    )

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/v1/evaluations")
    def create_evaluation(
        proposal: Annotated[Proposal, Body(openapi_examples=PROPOSAL_EXAMPLES)],
    ) -> Decision:
        result = evaluate(proposal.to_data())
        return Decision(
            decision_id=uuid4(),
            requester=proposal.requester,
            evaluated_at=datetime.now(UTC),
            model_version=result.model_version,
            factors=[FactorOut(code=f.code, description=f.description) for f in result.factors],
            score=result.score,
            band=result.band,
            pd_12m=format(result.pd_12m, "f"),
            input_hash=result.input_hash,
            disclaimer=DISCLAIMER,
        )

    return application


app = create_app()
