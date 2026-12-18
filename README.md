# CreditLens Lab

Mini plataforma de scoring de crédito para estudo. **Tudo é fictício**: os dados são sintéticos e
as regras de score são arbitrárias. O resultado é ilustrativo e **não serve para decisão real de
crédito**.

Entregas até agora: a API de avaliação (`specs/001-api-scoring-credito`) e a persistência com
auditoria (`specs/002-persistencia-auditoria`): cada proposta e cada decisão ficam gravadas no
MongoDB, sem alteração nem exclusão, e a carteira de clientes fica no Postgres. Batch com PySpark,
CI, Terraform e observabilidade vêm nas próximas etapas.

## Como rodar

Requisitos: Docker com Compose e [uv](https://docs.astral.sh/uv/).

```sh
cp .env.example .env             # troque as senhas; o .env nunca vai para o git
docker compose up --build -d     # API (8000), MongoDB e Postgres (só em 127.0.0.1)
curl -s localhost:8000/health    # {"status":"ok"}
docker compose down              # os dados ficam nos volumes; `down -v` apaga tudo
```

Documentação interativa em `http://localhost:8000/docs`.

## Avaliar uma proposta

```sh
curl -s localhost:8000/v1/evaluations -H 'content-type: application/json' -d '{
  "requester": "demo", "customer_id": "cli-0001", "monthly_income": "3000.00", "total_debt": "40000.00",
  "monthly_debt_payment": "1500.00", "credit_history_months": 24,
  "late_payments_24m": 2, "worst_delay_days_24m": 45,
  "past_defaults": 0, "has_open_default": false }'
```

A resposta é `201 Created`, com o cabeçalho `Location` apontando para a decisão gravada.
`customer_id` (1 a 64 letras, números, `-` ou `_`) identifica o cliente na carteira; use um
identificador fictício, nunca um documento real.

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
| `decision_id`, `proposal_id`, `customer_id` | identificadores desta decisão, da proposta e do cliente |
| `requester`, `evaluated_at` | quem pediu e quando (UTC, em milissegundos) |
| `model_version`, `input_hash` | versão do modelo e SHA-256 dos dados (não depende do solicitante, do cliente nem do horário) |

## Consultar o que foi gravado

| Rota | O que devolve |
|---|---|
| `POST /v1/evaluations` | avalia uma proposta nova e grava proposta e decisão |
| `GET /v1/decisions/{decision_id}` | a decisão e a proposta que a originou |
| `GET /v1/proposals/{proposal_id}/decisions` | histórico de decisões da proposta, da mais antiga para a mais recente |
| `POST /v1/proposals/{proposal_id}/evaluations` | reavalia a proposta guardada (nova decisão, as antigas ficam intactas) |
| `GET /v1/customers/{customer_id}/portfolio` | posição atual do cliente na carteira |

Não existe rota para alterar ou apagar registros. Se o MongoDB estiver fora, a API responde `503`
e **não devolve decisão** (uma decisão que não foi gravada não existe). Se só o Postgres estiver
fora, a decisão é gravada e devolvida, e a carteira fica desatualizada até ser refeita.

A carteira pode ser refeita do zero só a partir do histórico (é idempotente):

```sh
docker compose exec api python -m creditlens.rebuild
```

Contrato completo em [openapi.yaml](specs/002-persistencia-auditoria/contracts/openapi.yaml).

Os mesmos dados com a mesma versão do modelo dão sempre o mesmo score, faixa, PD e hash.
Inadimplência em aberto resulta sempre em faixa E. Propostas inválidas recebem `422` com a lista de
campos e motivos.

## Lote PySpark e relatório de inadimplência esperada

O lote lê a carteira do Postgres, recalcula score, faixa e PD de cada cliente com o **mesmo**
`evaluate()` da API e publica Parquet e um relatório por data de referência. Inadimplência esperada
de um cliente = PD de 12 meses × dívida total (perda de 100% sobre a exposição). Tudo é sintético e
ilustrativo.

Requisitos: **JDK 17 ou mais novo** (testado com o 25) e `uv sync` (o grupo `batch` traz PySpark,
pandas e pyarrow). A primeira execução baixa o driver JDBC do Postgres do Maven Central.

```sh
cp .env.example .env                                   # POSTGRES_DSN e BATCH_OUTPUT_DIR
docker compose up -d postgres                          # ou o Compose inteiro
uv run python -m creditlens.synthetic.portfolio --customers 100000 --seed 42 --reset
uv run python -m creditlens.batch --reference-date 2026-12-18
```

Saída em `$BATCH_OUTPUT_DIR/reference_date=<data>/model_version=<versão>/`: `results/`,
`rejections/` e `divergences/` (Parquet), `report.json`, `report.md` e `manifest.json` (escrito por
último: sem ele o resultado não vale). `runs/` guarda uma linha por tentativa, inclusive as que
falharam.

- **Idempotente:** a mesma fotografia da carteira dá o mesmo `execution_id` e arquivos idênticos;
  reexecutar substitui o resultado da chave inteira, sem duplicar.
- **Reprocessável:** cada data e versão tem a sua pasta; reprocessar uma não toca nas outras.
- **Seguro contra falha:** escreve num diretório de preparo e troca de uma vez; se falhar, o
  resultado anterior segue intacto. Uma trava por chave recusa duas execuções simultâneas (código 2).
- **Dados ruins:** linhas inválidas vão para `rejections/` com o motivo; linhas gravadas com a mesma
  versão do modelo e valor diferente do recalculado vão para `divergences/`.
- Códigos de saída: 0 sucesso, 1 falha de execução, 2 uso incorreto ou trava ocupada.

Em 100 mil clientes o lote leva cerca de 1 minuto. O ajuste da consulta analítica, de 531 ms para
1,8 ms, está em [docs/tuning-sql.md](docs/tuning-sql.md); para reproduzir:
`uv run python scripts/explain_portfolio.py --create-index`.

## Desenvolvimento

```sh
uv sync
uv run pytest                        # precisa do Docker: sobe MongoDB e Postgres reais (testcontainers)
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run python scripts/load_test.py   # com o Compose no ar; meta: p95 abaixo de 1 s
```

O cálculo vive em `src/creditlens/scoring` (sem dependência de web), e é o mesmo que o lote usa. A
constituição do projeto está em `.specify/memory/constitution.md`. O uso de IA no desenvolvimento
está em [docs/uso-de-ia.md](docs/uso-de-ia.md).
