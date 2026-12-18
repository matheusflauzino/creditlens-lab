"""Identidade determinística de uma execução (puro, sem Spark).

A impressão da fotografia é o SHA-256 das linhas `customer_id:decision_id` em ordem. O Spark calcula
o mesmo valor sobre a tabela; os testes conferem que os dois caminhos coincidem.
"""

import hashlib
from collections.abc import Iterable
from datetime import date


def snapshot_fingerprint(pairs: Iterable[tuple[str, str]]) -> str:
    lines = sorted(f"{customer}:{decision}" for customer, decision in pairs)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def execution_id(reference_date: date, model_version: str, fingerprint: str) -> str:
    return f"{reference_date.isoformat()}_{model_version}_{fingerprint[:12]}"
