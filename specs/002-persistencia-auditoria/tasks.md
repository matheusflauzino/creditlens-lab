---
description: "Tarefas de persistência e auditoria"
---

# Tasks: Persistência e Auditoria

**Input**: `specs/002-persistencia-auditoria/` (plan, spec, research, data-model, contracts, quickstart)

**Tests**: incluídos (constituição, princípio V). Persistência é testada contra MongoDB e Postgres
reais em contêiner (testcontainers); mocks de banco são proibidos. Em cada história, escreva os
testes antes e veja-os falhar.

**Formato**: `[ID] [P?] [História] Descrição com caminho`. `[P]` pode rodar em paralelo.
Caminhos são relativos à raiz do repositório. Campos citados como `data-model.md` `Entidade.campo`
seguem a definição canônica de `specs/002-persistencia-auditoria/data-model.md`.

**Ordem das fases**: segue a prioridade da spec (US1 P1; US2, US3 e US5 P2; US4 P3), então a
numeração das histórias não é sequencial.

## Phase 1: Setup

- [X] T001 Em `pyproject.toml`, acrescentar `pymongo>=4.20,<5` e `psycopg[binary,pool]>=3.3,<4` às dependências e `testcontainers[mongodb,postgres]>=4.15,<5` ao grupo `dev`; registrar o marcador `integration` do pytest; rodar `uv sync` para atualizar `uv.lock`
- [X] T002 [P] Criar `.env.example` com marcadores para `MONGO_USER`, `MONGO_PASSWORD`, `POSTGRES_USER`, `POSTGRES_PASSWORD` e `POSTGRES_DB`, e acrescentar a exceção `!.env.example` em `.gitignore` e `.dockerignore`

## Phase 2: Foundational

- [X] T003 [P] Criar `Settings` (dataclass imutável) lida de `MONGO_URL`, `MONGO_DB` e `POSTGRES_DSN`, com falha clara se faltar variável, em `src/creditlens/config.py`
- [X] T004 [P] Criar os registros imutáveis `ProposalRecord`, `DecisionRecord` e `PortfolioPosition` (dataclasses `frozen`, `Decimal` para dinheiro e PD, `UUID` para identificadores, `datetime` com fuso) em `src/creditlens/records.py`, com os campos de `data-model.md` (seções "ProposalRecord", "DecisionRecord" e "PortfolioPosition")
- [X] T005 [P] Criar `StorageUnavailable` e o pacote `src/creditlens/storage/` em `src/creditlens/storage/errors.py` e `src/creditlens/storage/__init__.py`
- [X] T006 Criar as fixtures de sessão de MongoDB (`mongo:8.0`) e Postgres (`postgres:18`, `driver=None`) com testcontainers, que devolvem `mongo_uri` e `postgres_dsn`, e uma limpeza entre testes (apagar o banco do MongoDB e `TRUNCATE portfolio` se existir), em `tests/conftest.py` (visível a `tests/integration` e `tests/contract`) e `tests/integration/__init__.py` (depende de T001)

**Checkpoint**: `uv run pytest tests/unit`, ruff e mypy continuam passando.

## Phase 3: User Story 1 - Registrar cada avaliação de forma auditável (P1) 🎯 MVP

**Goal**: avaliar uma proposta grava proposta e decisão antes de responder `201`; falha de
registro responde `503` sem decisão.

**Independent Test**: avaliar uma proposta e conferir que proposta e decisão estão no MongoDB com
o conteúdo devolvido, inclusive depois de recriar o cliente de banco.

### Tests

- [X] T007 [P] [US1] Testar `AuditStore` contra MongoDB real: inserir proposta e decisão, ler de volta e comparar (ida e volta de `Decimal128` com zeros à direita como `0.0820`, data com fuso truncada em milissegundos, UUID), criação idempotente dos índices e unicidade de `_id`, em `tests/integration/test_audit_store.py`
- [X] T008 [P] [US1] Testar `EvaluationService.evaluate_new` com bancos reais: grava proposta e decisão, devolve a mesma decisão gravada, e com MongoDB inalcançável (timeout curto) levanta `StorageUnavailable` sem devolver decisão, em `tests/integration/test_evaluate_service.py`
- [X] T009 [US1] Reescrever as fixtures de contrato para criar o app com `create_app(Settings)` apontando para os contêineres de teste, usar `with TestClient(...)` (para rodar o lifespan) e incluir `customer_id` no `payload`; adaptar `tests/contract/test_health.py`, em `tests/contract/conftest.py`
- [X] T010 [P] [US1] Atualizar `tests/contract/test_evaluations.py` (status `201`, cabeçalho `Location`, `proposal_id` e `customer_id` na resposta, hash independente de `customer_id`) e `tests/contract/test_validation.py` (casos de `Proposal.customer_id` inválido ou ausente; proposta rejeitada não grava nada)
- [X] T011 [P] [US1] Atualizar `tests/contract/test_traceability.py` para validar contra `specs/002-persistencia-auditoria/contracts/openapi.yaml` e `tests/contract/test_examples.py` para os exemplos com `customer_id` e status `201`
- [X] T012 [P] [US1] Testar a imutabilidade: o OpenAPI não tem rotas `PUT`, `PATCH` nem `DELETE`, e `AuditStore` não expõe método que altere ou apague, em `tests/contract/test_immutability.py`
- [X] T013 [P] [US1] Testar a persistência: uma segunda instância de `AuditStore` e um segundo app sobre os mesmos bancos enxergam proposta e decisão inalteradas, em `tests/integration/test_persistence.py`

### Implementation

- [X] T014 [US1] Implementar `AuditStore` (`MongoClient` com `tz_aware=True`, `uuidRepresentation="standard"` e `serverSelectionTimeoutMS` configurável; `ensure_indexes`; `insert_proposal`; `insert_decision`; `PyMongoError` vira `StorageUnavailable`) com as coleções e campos de `data-model.md` `ProposalRecord._id`, `ProposalRecord.customer_id`, `ProposalRecord.requester`, `ProposalRecord.received_at`, `ProposalRecord.input_hash`, `ProposalRecord.data`, `DecisionRecord._id`, `DecisionRecord.proposal_id`, `DecisionRecord.customer_id`, `DecisionRecord.requester`, `DecisionRecord.evaluated_at`, `DecisionRecord.model_version`, `DecisionRecord.input_hash`, `DecisionRecord.score`, `DecisionRecord.band`, `DecisionRecord.pd_12m` e `DecisionRecord.factors`, em `src/creditlens/storage/audit_store.py`
- [X] T015 [US1] Implementar `EvaluationService.evaluate_new` (calcula com `scoring.evaluate`, gera `proposal_id` e `decision_id`, trunca `evaluated_at` e `received_at` para milissegundos, grava a proposta e depois a decisão) em `src/creditlens/service.py`
- [X] T016 [US1] Acrescentar `Proposal.customer_id` (declarado logo depois de `requester`, conforme `data-model.md` `Proposal.customer_id`) e os campos `proposal_id` e `customer_id` ao schema de resposta `Decision`, em `src/creditlens/api/schemas.py`
- [X] T017 [P] [US1] Gerar `customer_id` sintético e aceitar `customer_id` em `to_payload` em `src/creditlens/synthetic/generator.py`
- [X] T018 [P] [US1] Acrescentar `customer_id` ao `_BASE` dos exemplos do Swagger em `src/creditlens/api/examples.py`
- [X] T019 [US1] Transformar `app` em `create_app(settings)` com lifespan que cria `AuditStore` e `EvaluationService`; fazer `POST /v1/evaluations` devolver `201` com `Location`; registrar o tratador de `StorageUnavailable` como `503` no formato `Errors`, em `src/creditlens/api/app.py` e `src/creditlens/api/errors.py`

**Checkpoint**: os testes das tarefas T007 a T013 passam; o MVP grava e responde `201`.

## Phase 4: User Story 2 - Consultar uma decisão pelo identificador (P2)

**Goal**: `GET /v1/decisions/{decision_id}` devolve a decisão e a proposta de origem.

**Independent Test**: avaliar, consultar pelo `decision_id` devolvido e comparar com a resposta.

### Tests

- [X] T020 [P] [US2] Testar `AuditStore.get_decision` e `get_proposal` (registro igual ao inserido; ausente devolve `None`) em `tests/integration/test_get_decision.py`
- [X] T021 [P] [US2] Testar `GET /v1/decisions/{decision_id}`: `200` com o mesmo conteúdo da avaliação mais a proposta, `404` para UUID inexistente e `422` para formato inválido, em `tests/contract/test_get_decision.py`

### Implementation

- [X] T022 [US2] Implementar `AuditStore.get_decision` e `AuditStore.get_proposal` em `src/creditlens/storage/audit_store.py`
- [X] T023 [US2] Criar `NotFoundError` e `EvaluationService.get_decision` em `src/creditlens/service.py`
- [X] T024 [US2] Criar os schemas `ProposalData` e `DecisionDetail` conforme `contracts/openapi.yaml` em `src/creditlens/api/schemas.py`
- [X] T025 [US2] Implementar a rota `GET /v1/decisions/{decision_id}` e o tratador de `NotFoundError` como `404` em `src/creditlens/api/app.py` e `src/creditlens/api/errors.py`

**Checkpoint**: US1 e US2 passam.

## Phase 5: User Story 3 - Listar o histórico de uma proposta (P2)

**Goal**: `GET /v1/proposals/{proposal_id}/decisions` lista as decisões, da mais antiga para a mais recente.

**Independent Test**: gravar duas decisões da mesma proposta direto pelo `AuditStore` e listar.

### Tests

- [X] T026 [P] [US3] Testar `AuditStore.list_decisions` (ordem por `evaluated_at` e desempate por `_id`; proposta sem decisões devolve lista vazia) em `tests/integration/test_history.py`
- [X] T027 [P] [US3] Testar `GET /v1/proposals/{proposal_id}/decisions`: `200` com duas decisões em ordem (a segunda inserida pelo `AuditStore`), `404` para proposta inexistente e `422` para UUID inválido, em `tests/contract/test_history.py`

### Implementation

- [X] T028 [US3] Implementar `AuditStore.list_decisions` usando o índice `(proposal_id, evaluated_at, _id)` de `data-model.md` em `src/creditlens/storage/audit_store.py`
- [X] T029 [US3] Implementar `EvaluationService.get_history`, com `NotFoundError` quando a proposta não existe, em `src/creditlens/service.py`
- [X] T030 [US3] Criar o schema `ProposalHistory` e a rota `GET /v1/proposals/{proposal_id}/decisions` em `src/creditlens/api/schemas.py` e `src/creditlens/api/app.py`

**Checkpoint**: US1 a US3 passam.

## Phase 6: User Story 5 - Manter a carteira de clientes avaliados (P2)

**Goal**: cada decisão atualiza a posição do cliente no Postgres; a carteira é consultável, legível por inteiro e reconstruível só pelo histórico.

**Independent Test**: avaliar duas propostas do mesmo cliente e uma de outro; a carteira tem duas linhas, e a do primeiro reflete a segunda avaliação.

### Tests

- [X] T031 [P] [US5] Testar `PortfolioStore` contra Postgres real: colunas e restrições iguais às de `data-model.md` (via `information_schema`), upsert que ignora decisão mais antiga e desempata por `decision_id`, duas threads aplicando decisões em ordens opostas terminam na mais recente, `get` ausente devolve `None` e leitura da tabela inteira por `SELECT` simples (FR-017), em `tests/integration/test_portfolio_store.py`
- [X] T032 [P] [US5] Testar a reconstrução com 1.000 clientes sintéticos e várias avaliações cada: esvaziar a tabela, reconstruir e obter carteira idêntica, e reconstruir de novo sem mudar nada (SC-006), em `tests/integration/test_rebuild.py`
- [X] T033 [P] [US5] Testar a falha da carteira: com o Postgres falhando depois da decisão gravada, a decisão é devolvida, fica registrada, o `warning` é emitido, e uma avaliação seguinte do cliente corrige a posição, em `tests/integration/test_portfolio_failure.py`
- [X] T034 [P] [US5] Testar `GET /v1/customers/{customer_id}/portfolio`: `200` com posição da decisão mais recente, duas avaliações do mesmo cliente não duplicam a linha, clientes distintos têm linhas distintas, `404` para cliente nunca avaliado e `422` para `customer_id` fora do formato, em `tests/contract/test_portfolio.py`

### Implementation

- [X] T035 [US5] Implementar `PortfolioStore` (`ConnectionPool(open=False)` com `open`, `wait` e `close`; `ensure_schema` com `CREATE TABLE IF NOT EXISTS` e índice em `band`; `apply` com `INSERT ... ON CONFLICT ... WHERE (decided_at, decision_id)` maior; `get`; `iter_all`; falhas viram `StorageUnavailable`) com as colunas e restrições de `data-model.md` `PortfolioPosition.customer_id`, `PortfolioPosition.proposal_id`, `PortfolioPosition.decision_id`, `PortfolioPosition.decided_at`, `PortfolioPosition.model_version`, `PortfolioPosition.score`, `PortfolioPosition.band`, `PortfolioPosition.pd_12m`, `PortfolioPosition.monthly_income`, `PortfolioPosition.total_debt`, `PortfolioPosition.monthly_debt_payment`, `PortfolioPosition.credit_history_months`, `PortfolioPosition.late_payments_24m`, `PortfolioPosition.worst_delay_days_24m`, `PortfolioPosition.past_defaults`, `PortfolioPosition.has_open_default` e `PortfolioPosition.input_hash`, em `src/creditlens/storage/portfolio_store.py`
- [X] T036 [US5] Implementar `AuditStore.latest_decisions_by_customer` (agregação com o índice `(customer_id, evaluated_at desc, _id desc)`, devolvendo decisão e proposta de cada cliente) em `src/creditlens/storage/audit_store.py`
- [X] T037 [US5] Fazer `EvaluationService` aplicar cada nova decisão à carteira depois do registro, registrando `warning` e seguindo se a carteira falhar, e implementar `get_portfolio` (com `NotFoundError`), em `src/creditlens/service.py`
- [X] T038 [US5] Criar o schema `PortfolioPosition` e a rota `GET /v1/customers/{customer_id}/portfolio`, validando o caminho com a regra de `data-model.md` `Proposal.customer_id`, em `src/creditlens/api/schemas.py` e `src/creditlens/api/app.py`
- [X] T039 [US5] Criar o `PortfolioStore` no lifespan (`ensure_schema` na subida e `close` no desligamento) e injetá-lo no serviço em `src/creditlens/api/app.py`
- [X] T040 [US5] Implementar `rebuild_portfolio(audit, portfolio)` e `main()` (`python -m creditlens.rebuild`), reaplicando o mesmo upsert, em `src/creditlens/rebuild.py`

**Checkpoint**: US1, US2, US3 e US5 passam; a carteira é reconstruível.

## Phase 7: User Story 4 - Reavaliar uma proposta registrada (P3)

**Goal**: `POST /v1/proposals/{proposal_id}/evaluations` cria uma nova decisão sem tocar nas anteriores.

**Independent Test**: reavaliar uma proposta e conferir nova decisão, anteriores intactas e mesmo resultado com o mesmo modelo.

### Tests

- [X] T041 [P] [US4] Testar `EvaluationService.reevaluate`: nova decisão com novo identificador e solicitante, anteriores intactas, mesmo score, faixa, PD, fatores e hash, posição da carteira atualizada, proposta inexistente levanta `NotFoundError`, e hash divergente (documento adulterado direto no MongoDB) levanta `IntegrityError` sem criar decisão, em `tests/integration/test_reevaluate.py`
- [X] T042 [P] [US4] Testar `POST /v1/proposals/{proposal_id}/evaluations`: `201` com `Location`, `404`, `422` sem `requester` ou com campo extra, e histórico com duas decisões em ordem, em `tests/contract/test_reevaluate.py`

### Implementation

- [X] T043 [US4] Implementar `EvaluationService.reevaluate` (busca a proposta, confere o hash recalculado contra `data-model.md` `ProposalRecord.input_hash`, calcula, grava e atualiza a carteira) e criar `IntegrityError` em `src/creditlens/service.py`
- [X] T044 [US4] Criar o schema `Reevaluation`, a rota `POST /v1/proposals/{proposal_id}/evaluations` e o tratador de `IntegrityError` como `500` no formato `Errors` em `src/creditlens/api/schemas.py`, `src/creditlens/api/app.py` e `src/creditlens/api/errors.py`

**Checkpoint**: todas as histórias passam.

## Phase 8: Polish

- [X] T045 Criar `compose.yaml` com `mongo` (`mongo:8.0`), `postgres` (`postgres:18`) e `api`: volumes nomeados, healthchecks, `depends_on` com `service_healthy`, variáveis vindas do `.env`, portas dos bancos só em `127.0.0.1`; confirmar o caminho do volume do Postgres 18 com um teste de reinício (`docker compose restart` mantém os dados)
- [X] T046 [P] Atualizar `scripts/load_test.py` para enviar `customer_id`, esperar `201` e medir também o p95 de `GET /v1/decisions/{id}` e `GET /v1/customers/{id}/portfolio` (SC-004 e SC-005)
- [X] T047 [P] Atualizar `README.md` com o `.env`, os novos endpoints, a reconstrução da carteira e o fato de `uv run pytest` precisar do Docker
- [X] T048 [P] Atualizar `CLAUDE.md` (serviço e lojas, comandos que exigem Docker, regras de imutabilidade e da carteira, `Proposal.customer_id` fora do hash)
- [X] T049 [P] Acrescentar a seção da etapa 2 a `docs/uso-de-ia.md`, sem marcar nenhum item de revisão do autor
- [X] T050 Executar todos os passos de `quickstart.md` contra o Compose (incluindo reinício, reconstrução e falha com `docker compose stop mongo`), corrigir divergências e derrubar o que foi iniciado
- [X] T051 Rodar `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest` e deixar tudo verde

## Dependencies & Execution Order

- Setup → Foundational → US1 → (US2, US3, US5) → US4 → Polish.
- T006 depende de T001. T009 vem antes de T010 a T013 (fixtures compartilhadas).
- US2, US3 e US5 dependem só de US1, mas todas editam `audit_store.py`, `service.py`, `schemas.py`
  e `app.py`; é mais seguro fazê-las em sequência (US2, US3, US5).
- US4 depende de US1 e de US5 (a reavaliação atualiza a carteira) e reaproveita `get_proposal` (US2).
- T037 e T039 dependem de T035; T040 depende de T036 e T035.
- T045 depende de T002 e de o app subir com os dois bancos (T039).

## Parallel Examples

- **US1**: T007, T008, T012 e T013 juntas; depois T010 e T011; T017 e T018 em paralelo com T014.
- **US2**: T020 e T021 juntas.
- **US3**: T026 e T027 juntas.
- **US5**: T031, T032, T033 e T034 juntas; T036 em paralelo com T035.
- **US4**: T041 e T042 juntas.
- **Polish**: T046, T047, T048 e T049 juntas.

## Implementation Strategy

1. Fases 1 a 3 entregam o MVP: avaliar grava e responde `201`. Pare e valide.
2. Some US2, US3 e US5, validando cada uma; a US5 é a ponte para o batch da etapa 3.
3. Feche com US4 e a Phase 8. Faça um commit a cada tarefa ou grupo lógico.
