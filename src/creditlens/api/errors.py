"""Erros de validação em português, no formato `Errors` de contracts/openapi.yaml."""

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from creditlens.service import IntegrityError, NotFoundError
from creditlens.storage.errors import StorageUnavailable

logger = logging.getLogger(__name__)

_FIXED_REASONS = {
    "missing": "campo obrigatório",
    "extra_forbidden": "campo não previsto",
    "json_invalid": "JSON malformado",
    "string_type": "deve ser texto",
    "int_type": "deve ser um número inteiro, sem aspas",
    "int_parsing": "deve ser um número inteiro, sem aspas",
    "bool_type": "deve ser true ou false",
    "bool_parsing": "deve ser true ou false",
    # único campo com padrão é customer_id
    "string_pattern_mismatch": "formato inválido: use 1 a 64 letras, números, hífen ou sublinhado",
    "model_attributes_type": "o corpo deve ser um objeto JSON",
    "dict_type": "o corpo deve ser um objeto JSON",
}


def _reason(error: Mapping[str, Any]) -> str:
    kind = str(error["type"])
    ctx: Mapping[str, Any] = error.get("ctx") or {}
    if kind in _FIXED_REASONS:
        return _FIXED_REASONS[kind]
    templates = {
        "greater_than": "deve ser maior que {gt}",
        "greater_than_equal": "deve ser maior ou igual a {ge}",
        "less_than": "deve ser menor que {lt}",
        "less_than_equal": "deve ser menor ou igual a {le}",
        "string_too_short": "deve ter no mínimo {min_length} caractere(s)",
        "string_too_long": "deve ter no máximo {max_length} caracteres",
    }
    if kind in templates:
        return templates[kind].format(**ctx)
    if kind == "value_error":
        return str(ctx.get("error", error["msg"]))
    return str(error["msg"])


def _field(error: Mapping[str, Any]) -> str:
    loc: Sequence[Any] = error["loc"]
    if error["type"] == "json_invalid" or len(loc) < 2:
        return "body"
    return ".".join(str(part) for part in loc[1:])


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{"field": _field(e), "reason": _reason(e)} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"errors": errors})


async def storage_unavailable_handler(_request: Request, exc: StorageUnavailable) -> JSONResponse:
    reason = "armazenamento indisponível; nenhuma decisão foi registrada nem devolvida"
    return JSONResponse(
        status_code=503, content={"errors": [{"field": "storage", "reason": reason}]}
    )


async def not_found_handler(_request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=404, content={"errors": [{"field": exc.field, "reason": exc.reason}]}
    )


async def integrity_error_handler(_request: Request, exc: IntegrityError) -> JSONResponse:
    logger.error("integridade violada: %s", exc)
    reason = "os dados guardados não conferem com o registro; a operação foi recusada"
    return JSONResponse(
        status_code=500, content={"errors": [{"field": "integrity", "reason": reason}]}
    )
