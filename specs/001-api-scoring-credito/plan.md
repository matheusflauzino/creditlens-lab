# Implementation Plan: API de Scoring de Crédito

**Branch**: `001-api-scoring-credito` | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

## Summary

API REST que valida uma proposta fictícia e devolve score (0 a 1000), faixa (A a E), PD, fatores
e dados de rastreio. O cálculo fica em um pacote puro, sem dependência de web, para o batch da
etapa 3 reusar. Sem persistência nesta etapa.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI 0.168, Pydantic 2.14, Uvicorn 0.58

**Storage**: N/A (etapa 2)

**Testing**: pytest 9.2, httpx2 (exigido pelo TestClient do Starlette); Ruff 0.17 e mypy 2.5 estrito

**Target Platform**: contêiner Linux, via Docker Compose

**Project Type**: serviço web

**Performance Goals**: p95 abaixo de 1 s com 20 solicitações simultâneas (SC-001)

**Constraints**: determinístico; dinheiro e PD em `Decimal`; execução local, sem conta AWS

**Scale/Scope**: um endpoint de avaliação e um de saúde

Versões resolvidas em 2026-12-17; o `uv.lock` fixa as exatas.

## Constitution Check

| Princípio | Situação | Como é atendido |
|---|---|---|
| I. Dados sintéticos | Passa | Gerador com semente fixa; aviso no README e em cada resposta |
| II. Contratos tipados | Passa | Pydantic v2, campos extras proibidos, dinheiro como texto decimal, mypy estrito |
| III. Rastreabilidade | Passa, com gravação na etapa 2 | Resposta traz solicitante, data, versão e hash; pacote de cálculo único |
| IV. Batch idempotente | Não se aplica | Etapa 3 |
| V. Testes | Passa | Unitários e de contrato; CI chega na etapa 4; sem persistência a testar |
| VI. Observabilidade | Adiado para a etapa 4 | A seção de Fluxo da constituição permite |
| VII. Simplicidade | Passa | Nenhum componente fora da lista; uso de IA anotado em `docs/uso-de-ia.md` |

Reavaliado após o design: sem violações.

## Project Structure

### Documentation (this feature)

```text
specs/001-api-scoring-credito/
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
├── scoring/              # puro, só biblioteca padrão: modelo, faixas, PD, fatores, hash
├── api/                  # FastAPI, schemas Pydantic, tratamento de erros
└── synthetic/            # gerador de propostas com semente
tests/
├── unit/
└── contract/
scripts/load_test.py      # SC-001
docs/uso-de-ia.md
pyproject.toml
uv.lock
Dockerfile
compose.yaml
README.md
```

**Structure Decision**: um único projeto. `scoring` não importa `api`, e é o que o batch usará.

## Complexity Tracking

Nada a justificar.
