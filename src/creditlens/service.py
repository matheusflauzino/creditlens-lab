"""Serviço de aplicação: orquestra cálculo, registro auditável e carteira."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from creditlens.records import DecisionRecord, PortfolioPosition, ProposalRecord
from creditlens.scoring.evaluate import evaluate
from creditlens.scoring.types import ProposalData
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.errors import StorageUnavailable
from creditlens.storage.portfolio_store import PortfolioStore

logger = logging.getLogger(__name__)


class NotFoundError(Exception):
    """O registro pedido não existe. `field` diz qual identificador não foi encontrado."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(reason)
        self.field = field
        self.reason = reason


class IntegrityError(Exception):
    """Os dados guardados não batem com o que deveriam (hash ou relação entre registros)."""


def utc_now_ms() -> datetime:
    """Agora em UTC, truncado para milissegundos: o BSON não guarda mais que isso."""
    now = datetime.now(UTC)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


class EvaluationService:
    def __init__(
        self,
        audit: AuditStore,
        portfolio: PortfolioStore,
        clock: Callable[[], datetime] = utc_now_ms,
    ) -> None:
        self._audit = audit
        self._portfolio = portfolio
        self._clock = clock

    def evaluate_new(
        self, data: ProposalData, *, customer_id: str, requester: str
    ) -> DecisionRecord:
        """Avalia uma proposta nova e a registra junto com a decisão.

        Grava a proposta e, depois, a decisão. Se a decisão falhar, sobra uma proposta sem decisões
        (ver research.md) e nenhuma decisão é devolvida.
        """
        result = evaluate(data)
        now = self._clock()
        proposal = ProposalRecord(
            proposal_id=uuid4(),
            customer_id=customer_id,
            requester=requester,
            received_at=now,
            input_hash=result.input_hash,
            data=data,
        )
        decision = DecisionRecord(
            decision_id=uuid4(),
            proposal_id=proposal.proposal_id,
            customer_id=customer_id,
            requester=requester,
            evaluated_at=now,
            model_version=result.model_version,
            input_hash=result.input_hash,
            score=result.score,
            band=result.band,
            pd_12m=result.pd_12m,
            factors=result.factors,
        )
        self._audit.insert_proposal(proposal)
        self._audit.insert_decision(decision)
        self._update_portfolio(decision, proposal)
        return decision

    def _update_portfolio(self, decision: DecisionRecord, proposal: ProposalRecord) -> None:
        """Decisão já registrada: falha da carteira só gera aviso (ela se refaz do histórico)."""
        try:
            self._portfolio.apply(decision, proposal)
        except StorageUnavailable:
            logger.warning(
                "carteira não atualizada para o cliente %s (decisão %s registrada); "
                "use `python -m creditlens.rebuild` para refazê-la",
                decision.customer_id,
                decision.decision_id,
                exc_info=True,
            )

    def get_decision(self, decision_id: UUID) -> tuple[DecisionRecord, ProposalRecord]:
        """Devolve a decisão e a proposta que a originou."""
        decision = self._audit.get_decision(decision_id)
        if decision is None:
            raise NotFoundError("decision_id", "decisão não encontrada")
        proposal = self._audit.get_proposal(decision.proposal_id)
        if proposal is None:
            raise IntegrityError(f"decisão {decision_id} sem a proposta {decision.proposal_id}")
        return decision, proposal

    def get_history(self, proposal_id: UUID) -> tuple[ProposalRecord, list[DecisionRecord]]:
        """Devolve a proposta e todas as suas decisões, da mais antiga para a mais recente."""
        proposal = self._audit.get_proposal(proposal_id)
        if proposal is None:
            raise NotFoundError("proposal_id", "proposta não encontrada")
        return proposal, self._audit.list_decisions(proposal_id)

    def get_position(self, customer_id: str) -> PortfolioPosition:
        position = self._portfolio.get(customer_id)
        if position is None:
            raise NotFoundError("customer_id", "cliente sem posição na carteira")
        return position

    def reevaluate(self, proposal_id: UUID, *, requester: str) -> DecisionRecord:
        """Calcula de novo uma proposta já registrada e acrescenta a decisão ao histórico."""
        proposal = self._audit.get_proposal(proposal_id)
        if proposal is None:
            raise NotFoundError("proposal_id", "proposta não encontrada")
        result = evaluate(proposal.data)
        if result.input_hash != proposal.input_hash:
            raise IntegrityError(
                f"proposta {proposal_id}: o hash dos dados guardados não confere com o registrado"
            )
        decision = DecisionRecord(
            decision_id=uuid4(),
            proposal_id=proposal.proposal_id,
            customer_id=proposal.customer_id,
            requester=requester,
            evaluated_at=self._clock(),
            model_version=result.model_version,
            input_hash=result.input_hash,
            score=result.score,
            band=result.band,
            pd_12m=result.pd_12m,
            factors=result.factors,
        )
        self._audit.insert_decision(decision)
        self._update_portfolio(decision, proposal)
        return decision
