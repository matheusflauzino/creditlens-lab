"""Reconstrói a carteira (Postgres) só a partir do histórico (MongoDB).

Uso: `python -m creditlens.rebuild`. É idempotente: rodar de novo dá o mesmo resultado.
"""

import logging

from creditlens.config import Settings
from creditlens.service import IntegrityError
from creditlens.storage.audit_store import AuditStore
from creditlens.storage.portfolio_store import PortfolioStore

logger = logging.getLogger(__name__)


def rebuild_portfolio(audit: AuditStore, portfolio: PortfolioStore) -> int:
    """Aplica a decisão mais recente de cada cliente e devolve quantos clientes foram vistos."""
    customers = 0
    for decision in audit.latest_decisions_by_customer():
        proposal = audit.get_proposal(decision.proposal_id)
        if proposal is None:
            raise IntegrityError(f"decisão {decision.decision_id} sem a proposta correspondente")
        portfolio.apply(decision, proposal)
        customers += 1
    return customers


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_env()
    audit = AuditStore.from_settings(settings)
    portfolio = PortfolioStore.from_settings(settings)
    portfolio.open()
    try:
        portfolio.ensure_schema()
        count = rebuild_portfolio(audit, portfolio)
        logger.info("carteira reconstruída: %d clientes", count)
    finally:
        portfolio.close()
        audit.close()


if __name__ == "__main__":
    main()
