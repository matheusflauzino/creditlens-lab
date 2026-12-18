"""Hash canônico dos dados de entrada (sem solicitante nem horário)."""

import hashlib
import json
from decimal import Decimal

from creditlens.scoring.types import ProposalData

_CENTS = Decimal("0.01")


def _money(value: Decimal) -> str:
    return format(value.quantize(_CENTS), "f")


def input_hash(data: ProposalData) -> str:
    canonical = {
        "credit_history_months": data.credit_history_months,
        "has_open_default": data.has_open_default,
        "late_payments_24m": data.late_payments_24m,
        "monthly_debt_payment": _money(data.monthly_debt_payment),
        "monthly_income": _money(data.monthly_income),
        "past_defaults": data.past_defaults,
        "total_debt": _money(data.total_debt),
        "worst_delay_days_24m": data.worst_delay_days_24m,
    }
    text = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()
