"""Aplicação FastAPI do CreditLens."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, cast
from uuid import UUID

from fastapi import Body, Depends, FastAPI, Path, Request, Response
from fastapi.exceptions import RequestValidationError

from creditlens.api.errors import (
    integrity_error_handler,
    not_found_handler,
    storage_unavailable_handler,
    validation_error_handler,
)
from creditlens.api.examples import PROPOSAL_EXAMPLES
from creditlens.api.schemas import (
    CUSTOMER_ID_PATTERN,
    Decision,
    DecisionDetail,
    PortfolioPositionOut,
    Proposal,
    ProposalHistory,
    ProposalOut,
    Reevaluation,
)
from creditlens.config import Settings
from creditlens.service import EvaluationService, IntegrityError, NotFoundError
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.errors import StorageUnavailable
from creditlens.storage.portfolio_store import PortfolioStore


def get_service(request: Request) -> EvaluationService:
    return cast(EvaluationService, request.app.state.service)


ServiceDep = Annotated[EvaluationService, Depends(get_service)]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Cria o app. Os bancos só são alcançados quando o lifespan roda (ao subir o servidor)."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        config = settings or Settings.from_env()
        audit = AuditStore.from_settings(config)
        portfolio = PortfolioStore.from_settings(config)
        try:
            audit.ensure_indexes()
            portfolio.open()
            portfolio.ensure_schema()
            application.state.service = EvaluationService(audit, portfolio)
            yield
        finally:
            portfolio.close()
            audit.close()

    application = FastAPI(
        title="CreditLens Scoring API",
        version="2.0.0",
        description="API fictícia de scoring de crédito. Resultados ilustrativos.",
        lifespan=lifespan,
    )

    # A supressão abaixo é necessária: o Starlette tipa o tratador como
    # Callable[[Request, Exception]], mas ele só recebe o tipo de exceção registrado.
    application.add_exception_handler(
        RequestValidationError,
        validation_error_handler,  # type: ignore[arg-type]
    )
    application.add_exception_handler(
        StorageUnavailable,
        storage_unavailable_handler,  # type: ignore[arg-type]
    )

    application.add_exception_handler(
        NotFoundError,
        not_found_handler,  # type: ignore[arg-type]
    )

    application.add_exception_handler(
        IntegrityError,
        integrity_error_handler,  # type: ignore[arg-type]
    )

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/v1/evaluations", status_code=201)
    def create_evaluation(
        proposal: Annotated[Proposal, Body(openapi_examples=PROPOSAL_EXAMPLES)],
        service: ServiceDep,
        response: Response,
    ) -> Decision:
        record = service.evaluate_new(
            proposal.to_data(), customer_id=proposal.customer_id, requester=proposal.requester
        )
        response.headers["Location"] = f"/v1/decisions/{record.decision_id}"
        return Decision.from_record(record)

    @application.get("/v1/decisions/{decision_id}")
    def get_decision(decision_id: UUID, service: ServiceDep) -> DecisionDetail:
        decision, proposal = service.get_decision(decision_id)
        return DecisionDetail(
            decision=Decision.from_record(decision), proposal=ProposalOut.from_record(proposal)
        )

    @application.post("/v1/proposals/{proposal_id}/evaluations", status_code=201)
    def reevaluate(
        proposal_id: UUID, body: Reevaluation, service: ServiceDep, response: Response
    ) -> Decision:
        record = service.reevaluate(proposal_id, requester=body.requester)
        response.headers["Location"] = f"/v1/decisions/{record.decision_id}"
        return Decision.from_record(record)

    @application.get("/v1/proposals/{proposal_id}/decisions")
    def get_history(proposal_id: UUID, service: ServiceDep) -> ProposalHistory:
        proposal, decisions = service.get_history(proposal_id)
        return ProposalHistory(
            proposal_id=proposal.proposal_id,
            customer_id=proposal.customer_id,
            decisions=[Decision.from_record(d) for d in decisions],
        )

    @application.get("/v1/customers/{customer_id}/portfolio")
    def get_portfolio(
        customer_id: Annotated[str, Path(pattern=CUSTOMER_ID_PATTERN)], service: ServiceDep
    ) -> PortfolioPositionOut:
        return PortfolioPositionOut.from_record(service.get_position(customer_id))

    return application


app = create_app()
