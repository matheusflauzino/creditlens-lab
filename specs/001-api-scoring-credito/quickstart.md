# Quickstart: validar a API de scoring

Guia do que deve funcionar depois de `/speckit-implement`. Requer Docker com Compose e `uv`.

## Subir e testar

```sh
docker compose up --build -d
curl -s localhost:8000/health          # {"status":"ok"}
uv run pytest
uv run ruff check .
uv run mypy
uv run python scripts/load_test.py     # p95 < 1 s com 20 simultâneas
```

## Cenários

Contrato em [contracts/openapi.yaml](./contracts/openapi.yaml); regras em
[data-model.md](./data-model.md).

```sh
curl -s localhost:8000/v1/evaluations -H 'content-type: application/json' -d '{
  "requester": "demo", "monthly_income": "3000.00", "total_debt": "40000.00",
  "monthly_debt_payment": "1500.00", "credit_history_months": 24,
  "late_payments_24m": 2, "worst_delay_days_24m": 45,
  "past_defaults": 0, "has_open_default": false }'
```

Esperado: score 632, faixa C, PD `0.0895`, fatores `LATE_PAYMENTS`, `COMMITMENT`,
`SHORT_HISTORY`.

| Mudança no exemplo | Esperado |
|---|---|
| Repetir sem mudar nada | mesmo score, PD e hash; outro `decision_id` |
| `has_open_default: true` | faixa E; primeiro fator `OPEN_DEFAULT` |
| `monthly_income: "0"` e `past_defaults: -1` | 422 listando os dois campos |
| Acrescentar `"cpf": "x"` | 422 para o campo não previsto |
