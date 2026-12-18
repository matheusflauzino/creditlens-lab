---
description: "Tarefas da API de scoring de crédito"
---

# Tasks: API de Scoring de Crédito

**Input**: `specs/001-api-scoring-credito/` (plan, spec, research, data-model, contracts, quickstart)

**Tests**: incluídos, pois o princípio V da constituição exige. Em cada história, escreva os
testes antes e veja-os falhar.

**Formato**: `[ID] [P?] [História] Descrição com caminho`. `[P]` pode rodar em paralelo.
Caminhos de código são relativos à raiz do repositório.

## Phase 1: Setup

- [X] T001 Criar `pyproject.toml` e `uv.lock` (Python 3.12, dependências e versões do plan.md, pytest, httpx) e os pacotes `src/creditlens/{scoring,api,synthetic}/__init__.py`
- [X] T002 Configurar Ruff, mypy estrito com o plugin do Pydantic e pytest em `pyproject.toml`
- [X] T003 [P] Criar `.gitignore` e `.dockerignore` (ambiente virtual, caches, `.env`, `.claude/settings.local.json`)

## Phase 2: Foundational

- [X] T004 Criar os tipos puros (entrada do cálculo, resultado, faixa) com `Decimal`, só biblioteca padrão, em `src/creditlens/scoring/types.py`
- [X] T005 [P] Criar o esqueleto da aplicação com `GET /health` conforme `contracts/openapi.yaml` em `src/creditlens/api/app.py`
- [X] T006 [P] Testar `GET /health` em `tests/contract/test_health.py`
- [X] T007 Criar o gerador de propostas sintéticas válidas, com semente fixa e respeitando data-model.md, em `src/creditlens/synthetic/generator.py`

**Checkpoint**: `uv run pytest`, `uv run ruff check .` e `uv run mypy` passam.

## Phase 3: User Story 1 - Avaliar uma proposta (P1) 🎯 MVP

**Goal**: proposta válida devolve score, faixa, PD, hash e aviso.

**Independent Test**: o exemplo do quickstart.md devolve score 632, faixa C e PD `0.0895`.

### Tests

- [X] T008 [P] [US1] Testar penalidades, arredondamento, tetos, limites das faixas (349/350, 499/500, 649/650, 799/800) e PD em `tests/unit/test_model.py`
- [X] T009 [P] [US1] Testar que `"5000"` e `"5000.00"` geram o mesmo hash e que o solicitante não o altera em `tests/unit/test_hashing.py`
- [X] T010 [P] [US1] Testar com o gerador: 1.000 reavaliações idênticas (SC-002) e 1.000 pares sem violar FR-007 (SC-004) em `tests/unit/test_properties.py`
- [X] T011 [P] [US1] Testar os cenários de aceitação 1 a 4 contra `POST /v1/evaluations` em `tests/contract/test_evaluations.py`

### Implementation

- [X] T012 [US1] Implementar o `scorecard-1.0.0` (penalidades, tetos, faixas) conforme data-model.md em `src/creditlens/scoring/model.py`
- [X] T013 [US1] Implementar a PD conforme research.md em `src/creditlens/scoring/pd.py`
- [X] T014 [P] [US1] Implementar o hash canônico conforme research.md em `src/creditlens/scoring/hashing.py`
- [X] T015 [US1] Criar os schemas de entrada e resposta (campos e tipos; dinheiro em `Decimal`; `disclaimer`) em `src/creditlens/api/schemas.py`
- [X] T016 [US1] Implementar `POST /v1/evaluations` chamando o pacote `scoring` em `src/creditlens/api/app.py`

**Checkpoint**: MVP demonstrável.

## Phase 4: User Story 2 - Recusar dados inválidos (P2)

**Goal**: proposta inválida recebe 422 com todos os campos e motivos, sem decisão.

**Independent Test**: cada caso de Edge Cases da spec.md devolve o campo e o motivo certos.

### Tests

- [X] T017 [P] [US2] Testar cada caso inválido, vários erros juntos, JSON malformado e dinheiro como número em `tests/contract/test_validation.py`

### Implementation

- [X] T018 [US2] Aplicar em `src/creditlens/api/schemas.py`, conforme research.md, as regras de data-model.md para `Proposal.requester`, `Proposal.monthly_income`, `Proposal.total_debt`, `Proposal.monthly_debt_payment`, `Proposal.credit_history_months`, `Proposal.late_payments_24m`, `Proposal.worst_delay_days_24m`, `Proposal.past_defaults` e `Proposal.has_open_default`, proibindo campos extras
- [X] T019 [US2] Criar o tratador de erros em português no formato `Errors` do contrato em `src/creditlens/api/errors.py` e registrá-lo em `src/creditlens/api/app.py`

**Checkpoint**: US1 continua passando e SC-003 está coberto.

## Phase 5: User Story 3 - Entender e rastrear a decisão (P3)

**Goal**: a resposta traz fatores, identificador, solicitante, data e versão.

**Independent Test**: o exemplo do quickstart.md devolve `LATE_PAYMENTS`, `COMMITMENT`, `SHORT_HISTORY`.

### Tests

- [X] T020 [P] [US3] Testar seleção e ordem dos fatores, incluindo tetos, empates e lista vazia, em `tests/unit/test_factors.py`
- [X] T021 [P] [US3] Testar os campos de `Decision` contra o contrato em `tests/contract/test_traceability.py`

### Implementation

- [X] T022 [US3] Implementar a seleção de até 3 fatores conforme data-model.md em `src/creditlens/scoring/factors.py`
- [X] T023 [US3] Incluir `factors`, `decision_id`, `requester`, `evaluated_at` (UTC) e `model_version` em `src/creditlens/api/schemas.py` e `src/creditlens/api/app.py`

**Checkpoint**: as três histórias passam.

## Phase 6: Polish

- [X] T024 Criar `Dockerfile` (`python:3.12-slim`, usuário sem privilégios) e `compose.yaml` com healthcheck
- [X] T025 [P] Criar o teste de carga com 20 solicitações simultâneas e p95 (SC-001) em `scripts/load_test.py`
- [X] T026 [P] Escrever `README.md` com aviso de uso ilustrativo, como rodar e como interpretar a resposta (SC-005)
- [X] T027 [P] Registrar o que foi feito com IA e o que o autor revisou em `docs/uso-de-ia.md`
- [X] T028 Executar todos os passos e cenários do quickstart.md e corrigir o que divergir

## Dependencies & Execution Order

- Setup → Foundational → US1 → US2 → US3 → Polish.
- US2 e US3 dependem de US1. São independentes entre si, mas ambas editam `schemas.py` e
  `app.py`, então é melhor fazê-las em sequência.
- T012 antes de T016 e T022; T013 a T015 antes de T016.

## Parallel Examples

- **US1**: T008, T009, T010 e T011 juntas; T014 em paralelo com T012.
- **US3**: T020 e T021 juntas.
- **Polish**: T025, T026 e T027 juntas.

## Implementation Strategy

1. Fases 1 a 3 entregam o MVP; pare e valide.
2. Some US2, depois US3, validando cada uma.
3. Feche com a Phase 6. Faça um commit a cada tarefa ou grupo lógico, se houver git.
