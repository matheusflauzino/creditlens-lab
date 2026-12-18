# CreditLens Lab

Mini plataforma de scoring de crédito para estudo. **Tudo é fictício**: os dados são sintéticos e
as regras de score são arbitrárias. O resultado é ilustrativo e **não serve para decisão real de
crédito**.

Esta primeira entrega é a API de avaliação (`specs/001-api-scoring-credito`). Persistência,
batch com PySpark, CI, Terraform e observabilidade vêm nas próximas etapas.

## Como rodar

Requisitos: Docker com Compose e [uv](https://docs.astral.sh/uv/).

```sh
docker compose up --build -d     # API em http://localhost:8000
curl -s localhost:8000/health    # {"status":"ok"}
docker compose down
```

Documentação interativa em `http://localhost:8000/docs`.

## Avaliar uma proposta

```sh
curl -s localhost:8000/v1/evaluations -H 'content-type: application/json' -d '{
  "requester": "demo", "monthly_income": "3000.00", "total_debt": "40000.00",
  "monthly_debt_payment": "1500.00", "credit_history_months": 24,
  "late_payments_24m": 2, "worst_delay_days_24m": 45,
  "past_defaults": 0, "has_open_default": false }'
```

Dinheiro vai **como texto** (`"3000.00"`, até 2 casas). Número JSON é rejeitado, para o valor
nunca passar por `float`. Os campos e as regras estão em
[data-model.md](specs/001-api-scoring-credito/data-model.md) e o contrato em
[openapi.yaml](specs/001-api-scoring-credito/contracts/openapi.yaml).

## Como ler a resposta

| Campo | Significado |
|---|---|
| `score` | 0 a 1000; maior é menor risco |
| `band` | A (800+), B (650-799), C (500-649), D (350-499), E (abaixo de 350) |
| `pd_12m` | probabilidade de inadimplência em 12 meses, de 0 a 1, como texto |
| `factors` | até 3 motivos que mais reduziram o score |
| `decision_id`, `requester`, `evaluated_at` | quem pediu, quando, e o identificador desta decisão |
| `model_version`, `input_hash` | versão do modelo e SHA-256 dos dados (não depende do solicitante nem do horário) |

Os mesmos dados com a mesma versão do modelo dão sempre o mesmo score, faixa, PD e hash.
Inadimplência em aberto resulta sempre em faixa E. Propostas inválidas recebem `422` com a lista de
campos e motivos.

## Desenvolvimento

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/load_test.py   # com a API no ar; meta: p95 abaixo de 1 s
```

O cálculo vive em `src/creditlens/scoring` (sem dependência de web), para o batch reusar. A
constituição do projeto está em `.specify/memory/constitution.md`. O uso de IA no desenvolvimento
está em [docs/uso-de-ia.md](docs/uso-de-ia.md).
