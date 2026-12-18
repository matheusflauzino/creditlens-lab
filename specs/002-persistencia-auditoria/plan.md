# Implementation Plan: Persistência e Auditoria

**Branch**: `002-persistencia-auditoria` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

## Summary

Cada avaliação passa a gravar a proposta e a decisão em MongoDB (registro auditável, só de
acréscimo) e a manter uma posição por cliente em Postgres (carteira, uma projeção do histórico).
Entram quatro consultas e a reavaliação de propostas. O cálculo da etapa 1 não muda. Um serviço
de aplicação orquestra o fluxo; a carteira pode ser refeita só pelo histórico.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: as da etapa 1, mais PyMongo 4.20, psycopg 3.3 com `psycopg_pool` 3.3

**Storage**: MongoDB 8.0 (propostas e decisões); Postgres 18 (carteira)

**Testing**: pytest; testcontainers 4.15 sobem MongoDB e Postgres reais (constituição, princípio V)

**Target Platform**: contêineres Linux, via Docker Compose

**Project Type**: serviço web

**Performance Goals**: avaliação p95 abaixo de 1 s com 20 simultâneas; consultas p95 abaixo de 1 s

**Constraints**: dinheiro e PD sem `float`; drivers síncronos (endpoints já são síncronos);
credenciais fora do repositório

**Scale/Scope**: 5 endpoints novos ou alterados; 2 coleções e 1 tabela

Versões resolvidas em 2026-12-18; `uv.lock` fixa as exatas.

## Constitution Check

| Princípio | Situação | Como é atendido |
|---|---|---|
| I. Dados sintéticos | Passa | `customer_id` é opaco e restrito a `[A-Za-z0-9_-]`; sem dado pessoal |
| II. Contratos tipados | Passa | Pydantic v2 nos novos schemas; registros internos são dataclasses imutáveis; mypy estrito |
| III. Rastreabilidade | Passa | Decisão guarda solicitante, data, versão e hash; histórico só de acréscimo; a reavaliação confere o hash dos dados guardados |
| IV. Batch idempotente | Parcial | A reconstrução da carteira é idempotente; o batch em si é a etapa 3 |
| V. Testes | Passa | Persistência testada contra MongoDB e Postgres reais em contêiner |
| VI. Observabilidade | Adiada para a etapa 4 | Só um `warning` quando a carteira falha; permitido pela seção de Fluxo da constituição |
| VII. Simplicidade | Passa | Sem transações, ORM nem migrador; novas dependências justificadas em research.md |

Reavaliado após o design: sem violações. A restrição "credenciais não são versionadas" molda o
Compose (`.env` ignorado, `.env.example` versionado).

## Project Structure

### Documentation (this feature)

```text
specs/002-persistencia-auditoria/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/openapi.yaml
└── tasks.md              # criado por /speckit-tasks
```

### Source Code (repository root)

```text
src/creditlens/
├── config.py             # Settings lidas do ambiente
├── records.py            # ProposalRecord, DecisionRecord, PortfolioPosition (dataclasses)
├── service.py            # EvaluationService: orquestra cálculo, registro e carteira
├── rebuild.py            # python -m creditlens.rebuild
├── storage/
│   ├── errors.py         # StorageUnavailable
│   ├── audit_store.py    # MongoDB: só inserir e consultar
│   └── portfolio_store.py# Postgres: upsert, consulta e leitura da carteira inteira
├── scoring/              # inalterado
├── synthetic/            # ganha customer_id
└── api/                  # app.py vira create_app(); novos schemas, rotas e erros
tests/
├── unit/                 # inalterado (sem Docker)
├── contract/             # passa a usar bancos reais
└── integration/          # stores, serviço, reconstrução, falhas
.env.example
compose.yaml              # api + mongo + postgres
```

**Structure Decision**: o mesmo projeto único. `scoring` continua sem conhecer banco nem web. A
API só chama o serviço, e o serviço só conhece as duas lojas.

**Alterações em contratos da etapa 1**: `Proposal` ganha `customer_id`, e a resposta da avaliação
ganha `proposal_id` e `customer_id` e passa a ser `201`. Os campos de `Proposal` seguem
`specs/001-api-scoring-credito/data-model.md`, com o acréscimo definido aqui em `data-model.md`.

## Complexity Tracking

Nada a justificar. A troca consciente (proposta órfã em vez de transação) está em research.md.
