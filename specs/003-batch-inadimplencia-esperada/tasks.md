---
description: "Tarefas do batch da carteira e do relatório de inadimplência esperada"
---

# Tasks: Batch da Carteira e Relatório de Inadimplência Esperada

**Input**: `specs/003-batch-inadimplencia-esperada/` (plan, spec, research, data-model, contracts, quickstart)

**Tests**: incluídos (constituição, princípio V). O lote é testado com Spark local e Postgres real
em contêiner (testcontainers); mocks de banco são proibidos. Em cada história, escreva os testes
antes e veja-os falhar.

**Formato**: `[ID] [P?] [História] Descrição com caminho`. `[P]` pode rodar em paralelo.
Caminhos são relativos à raiz do repositório. Campos citados como `data-model.md` `Entidade.campo`
seguem a definição canônica de `specs/003-batch-inadimplencia-esperada/data-model.md`; os da
proposta seguem `specs/001-api-scoring-credito/data-model.md`.

**Pré-requisito do ambiente**: JDK 17 ou mais novo (há o 25.0.5); a primeira execução do Spark
baixa o driver JDBC do Postgres e precisa de rede.

## Phase 1: Setup

- [X] T001 Em `pyproject.toml`, criar o grupo de dependências `batch` com `pyspark>=4.3,<4.4` e `pyarrow`, incluí-lo no grupo `dev` (`include-group`), acrescentar a exceção do mypy para `pyarrow.*` (`ignore_missing_imports`, com o motivo "sem tipos publicados" em comentário ao lado) e rodar `uv sync` para atualizar `uv.lock`; confirmar que `uv run python -c "import pyspark"` funciona e que o grupo `batch` não entra na imagem da API (`uv sync --no-dev`)
- [X] T002 [P] Acrescentar `data/` ao `.gitignore` e `BATCH_OUTPUT_DIR=./data/batch` ao `.env.example`, sem nenhum segredo
- [X] T003 [P] Criar o pacote `src/creditlens/batch/__init__.py` e `src/creditlens/batch/__main__.py` (chama `cli.main()` e sai com o código devolvido)

## Phase 2: Foundational

- [X] T004 [P] Criar as dataclasses imutáveis `ExecutionRecord`, `RejectionRow`, `BandLine` e `Report` em `src/creditlens/batch/models.py`, com os campos de `data-model.md` `ExecutionRecord.execution_id`, `ExecutionRecord.status`, `ExecutionRecord.rows_read`, `ExecutionRecord.rows_written`, `ExecutionRecord.rows_rejected`, `ExecutionRecord.rejections_by_reason` e `Report.bands`; dinheiro e PD como `Decimal`
- [X] T005 [P] Testar e criar `BatchSettings` em `tests/unit/test_batch_config.py` e `src/creditlens/batch/config.py`: ler `POSTGRES_DSN` e `BATCH_OUTPUT_DIR` do ambiente, converter o DSN em URL JDBC com usuário e senha separados (a senha nunca aparece na URL nem em `repr`), erro claro se faltar variável
- [X] T006 [P] Escrever primeiro os testes de `validate_row` em `tests/unit/test_batch_validate.py`: uma linha válida passa; cada violação das regras de `specs/001-api-scoring-credito/data-model.md` `monthly_income`, `total_debt`, `monthly_debt_payment`, `credit_history_months`, `late_payments_24m`, `worst_delay_days_24m` e `past_defaults` gera o motivo em português de `data-model.md` `RejectionRow.reason`; várias violações viram uma só mensagem separada por `; `; e um teste de paridade que compara o veredito com o `Proposal` da API em propostas sintéticas válidas e adulteradas
- [X] T007 Implementar `validate_row` (função pura, só biblioteca padrão e `ProposalData`) em `src/creditlens/batch/validate.py` até T006 passar (depende de T006)
- [X] T008 [P] Escrever primeiro os testes do gerador de carteira em `tests/integration/test_synthetic_portfolio.py`: `--customers N` cria N linhas em `portfolio` com score, faixa, PD e hash iguais ao `evaluate()`; a mesma semente dá a mesma carteira; `--invalid-rate R` cria exatamente `round(N*R)` linhas que passam nos `CHECK` do banco mas reprovam em `validate_row`; `--model-version` grava a versão pedida; `--reset` esvazia antes; falha clara sem `POSTGRES_DSN`
- [X] T009 Implementar `python -m creditlens.synthetic.portfolio` (`--customers`, `--seed`, `--invalid-rate`, `--model-version`, `--reset`) em `src/creditlens/synthetic/portfolio.py`, reaproveitando `generate_proposals` e `evaluate`, criando a tabela com `PortfolioStore.ensure_schema` e carregando com `COPY` do psycopg, com identificadores `cli-NNNNNN` (depende de T008)
- [X] T010 Criar as fixtures `spark` (sessão de escopo `session`, `local[2]`, `spark.sql.session.timeZone=UTC`, `spark.sql.shuffle.partitions=4`, sem UI, `spark.jars.packages=org.postgresql:postgresql:42.7.15`) e `batch_settings` (DSN do contêiner e diretório de saída em `tmp_path`) em `tests/integration/conftest.py`, e um auxiliar `load_portfolio(dsn, rows)` que usa o gerador de T009 (depende de T001 e T009)

**Checkpoint**: `uv run pytest tests/unit`, ruff e mypy passam; o gerador carrega 100 mil linhas.

## Phase 3: User Story 1 - Recalcular a carteira inteira e guardar o resultado (P1) 🎯 MVP

**Goal**: `python -m creditlens.batch --reference-date D` lê a carteira, recalcula com o `evaluate()` e
publica `results/` e `manifest.json` para a chave `(D, versão)`, sem tocar em carteira nem histórico.

**Independent Test**: carregar 200 clientes, rodar o lote e conferir uma linha por cliente com os
valores do `evaluate()`, e a tabela `portfolio` idêntica antes e depois.

### Tests for User Story 1

- [X] T011 [P] [US1] Testar o job completo em `tests/integration/test_batch_results.py`: com 200 clientes, `results/` tem uma linha por `customer_id`, com as colunas e tipos de `data-model.md` `ResultRow.pd_12m`, `ResultRow.exposure` e `ResultRow.expected_default` (decimais exatos, nunca `float`), `execution_id` e `reference_date` iguais aos do manifesto, `stored_band` e `stored_model_version` vindos da carteira; a tabela `portfolio` é idêntica antes e depois; o manifesto traz as contagens de `data-model.md` `ExecutionRecord.rows_read` e `ExecutionRecord.rows_written`
- [X] T012 [P] [US1] Testar a paridade com a API (SC-002) em `tests/integration/test_batch_parity.py`: 10 mil propostas sintéticas, score, faixa, PD, hash e versão do lote iguais ao `evaluate()` em 100% dos casos, incluindo casos de fronteira de faixa e tetos
- [X] T013 [P] [US1] Testar o identificador e a impressão da fotografia em `tests/unit/test_batch_identity.py`: `execution_id` segue `data-model.md` `ExecutionRecord.execution_id`, é determinístico, muda quando uma linha muda e não depende da ordem das linhas

### Implementation for User Story 1

- [X] T014 [US1] Criar `src/creditlens/batch/job.py` com a leitura JDBC da carteira (opção `query`, sem `partitionColumn`, esquema explícito em decimais), a impressão da fotografia (SHA-256 das linhas `customer_id:decision_id` ordenadas, calculada no Spark) e `execution_id` conforme `data-model.md` `ExecutionRecord.execution_id`
- [X] T015 [US1] Em `src/creditlens/batch/job.py`, aplicar `mapInArrow` com esquema de saída explícito: monta `ProposalData` com `Decimal`, chama `validate_row` e `evaluate()`, devolve colunas de `ResultRow` mais `status` e `reason`; ordenar por `customer_id` e manter uma partição na escrita
- [X] T016 [US1] Criar `src/creditlens/batch/publish.py` com o preparo em `.staging/<execução>-<uuid>`, a escrita do Parquet de `results/`, o `manifest.json` por último (campos de `data-model.md` `ExecutionRecord.status`, `ExecutionRecord.started_at` e `ExecutionRecord.finished_at`, horários em UTC) e a troca por `os.replace` com o destino antigo indo antes para `.trash/`
- [X] T017 [US1] Criar `src/creditlens/batch/cli.py` (`--reference-date`, `--output-dir`; data ISO, não futura, em UTC) e ligar `__main__`: executa job e publicação, imprime o resumo de `contracts/cli.md`, devolve 0, e mensagens de erro em português no `stderr`
- [X] T018 [US1] Rodar `uv run pytest tests/integration/test_batch_results.py tests/integration/test_batch_parity.py tests/unit/test_batch_identity.py`, ruff e mypy e corrigir (depende de T011 a T017)

**Checkpoint**: o MVP roda e a paridade com a API é de 100%.

## Phase 4: User Story 2 - Relatório de inadimplência esperada (P1)

**Goal**: toda execução bem-sucedida publica `report.json` e `report.md` com as 5 faixas, o total, a
migração de faixas e o aviso de dados sintéticos.

**Independent Test**: carteira pequena de valores conhecidos; o relatório bate com a conta à mão.

### Tests for User Story 2

- [X] T019 [P] [US2] Testar `build_report` e a renderização em `tests/unit/test_batch_report.py`: valores calculados à mão por faixa e total; faixa vazia aparece com zeros (`0.0000` em `data-model.md` `Report.bands`); soma das faixas igual ao total; PD média com 4 casas e meio para cima; inadimplência esperada com 6 casas; migração só com linhas que mudaram e só quando a versão difere; `disclaimer` presente no JSON e no Markdown; `report.json` valida contra `$defs/Report` de `contracts/manifest.schema.json` e não contém horário
- [X] T020 [P] [US2] Testar o relatório de ponta a ponta em `tests/integration/test_batch_report.py`: carteira de 10 clientes com PD e dívidas conhecidas, o `report.json` publicado bate com os totais esperados, `report.md` lista as 5 faixas e o `manifest.json` valida contra `$defs/Manifest`; uma carteira gravada com versão antiga produz a matriz de migração

### Implementation for User Story 2

- [X] T021 [US2] Em `src/creditlens/batch/job.py`, agregar em `DecimalType` por faixa (clientes, soma da exposição, soma da PD, soma de `expected_default`) e a contagem por par (faixa gravada, faixa nova), devolvendo valores `Decimal` exatos ao driver
- [X] T022 [US2] Criar `src/creditlens/batch/report.py` (sem Spark): `build_report` conforme `data-model.md` `Report.bands`, `Report.total` e `Report.migration`, com `ROUND_HALF_UP` da PD média, as 5 faixas sempre presentes e o `disclaimer`; `render_json` determinístico (chaves ordenadas, sem horário) e `render_markdown`
- [X] T023 [US2] Em `src/creditlens/batch/publish.py`, gravar `report.json` e `report.md` no preparo antes do manifesto, e em `src/creditlens/batch/cli.py` imprimir o total esperado no resumo
- [X] T024 [US2] Rodar `uv run pytest tests/unit/test_batch_report.py tests/integration/test_batch_report.py`, ruff e mypy e corrigir (depende de T019 a T023)

**Checkpoint**: US1 e US2 juntas entregam o valor de negócio da etapa.

## Phase 5: User Story 3 - Reexecutar e reprocessar com segurança (P2)

**Goal**: mesma chave, mesma fotografia, mesmo resultado; falha no meio não deixa rastro; datas
convivem; execução concorrente é recusada.

**Independent Test**: rodar duas vezes e comparar; falhar de propósito e rodar de novo.

### Tests for User Story 3

- [X] T025 [P] [US3] Testar a idempotência (SC-003) em `tests/integration/test_batch_idempotence.py`: duas execuções com a mesma carteira dão o mesmo conjunto de linhas em `results/` (lido e ordenado), `report.json` byte a byte igual, nenhuma linha duplicada e dois arquivos em `runs/`; com uma linha alterada na carteira o `execution_id` muda e o resultado é substituído por inteiro
- [X] T026 [P] [US3] Testar a falha no meio (SC-004) em `tests/integration/test_batch_failure.py`: com `BATCH_FAIL_AT=publish` o código é 1, o resultado anterior segue válido e intacto, `.staging/` não tem sobras ao terminar, `runs/` registra `status: failure` com `data-model.md` `ExecutionRecord.error` preenchido, e uma nova execução termina igual a uma execução limpa; uma chave sem resultado anterior continua sem diretório depois da falha
- [X] T027 [P] [US3] Testar a recuperação em `tests/unit/test_batch_publish.py`: preparo velho é apagado ao iniciar; se `.trash/` guarda um resultado e o destino sumiu, ele é restaurado; um diretório de chave sem `manifest.json` nunca é tratado como válido
- [X] T028 [P] [US3] Testar reprocessamento e recusas em `tests/integration/test_batch_reprocess.py`: duas datas convivem e reprocessar uma não altera a outra; data futura e formato inválido saem com código 2 e mensagem clara; segunda execução simultânea da mesma chave sai com código 2 enquanto a primeira segura a trava; chaves diferentes não se bloqueiam

### Implementation for User Story 3

- [X] T029 [US3] Em `src/creditlens/batch/publish.py`, implementar a trava `flock` não bloqueante por chave em `.locks/`, a recuperação ao iniciar (limpar `.staging/`, restaurar `.trash/`), o gancho de falha de teste `BATCH_FAIL_AT=publish` (antes da troca; ignorado se a variável não existir) e o registro `runs/<execução>_<horário UTC>.json` de cada tentativa, inclusive as que falham
- [X] T030 [US3] Em `src/creditlens/batch/cli.py`, aplicar os códigos de saída de `contracts/cli.md` (0 sucesso, 1 falha com tentativa registrada, 2 recusa antes de começar por data inválida, trava ocupada ou configuração ausente), sempre com a mensagem em português
- [X] T031 [US3] Rodar `uv run pytest tests/integration/test_batch_idempotence.py tests/integration/test_batch_failure.py tests/unit/test_batch_publish.py tests/integration/test_batch_reprocess.py`, ruff e mypy e corrigir (depende de T025 a T030)

**Checkpoint**: a garantia do princípio IV da constituição está coberta por testes.

## Phase 6: User Story 4 - Rejeitar dados ruins sem derrubar o lote (P2)

**Goal**: linhas inválidas viram rejeições explicadas; divergências contra a carteira são contadas e
listadas; carteira vazia ou toda inválida termina sem erro.

**Independent Test**: 1% de linhas inválidas injetadas; o lote termina e rejeita exatamente essas.

### Tests for User Story 4

- [X] T032 [P] [US4] Testar rejeições (SC-006) em `tests/integration/test_batch_rejections.py`: com `--invalid-rate 0.01` sobre 2 mil clientes o lote termina com código 0, `rejections/` contém exatamente os 20 clientes injetados com `data-model.md` `RejectionRow.reason`, `rows_read = rows_written + rows_rejected`, `rejections_by_reason` bate com as linhas, e os rejeitados não aparecem em `results/` nem nas somas do relatório
- [X] T033 [P] [US4] Testar bordas em `tests/integration/test_batch_edges.py`: carteira vazia e carteira toda inválida terminam com código 0, relatório zerado e registro dizendo que não havia linhas válidas; cliente com dívida zero conta na faixa com exposição e perda esperada zero
- [X] T034 [P] [US4] Testar divergências em `tests/integration/test_batch_divergences.py`: alterar `score`, `band`, `pd_12m` e `input_hash` de clientes da carteira com a mesma versão do modelo produz linhas em `divergences/` com `data-model.md` `DivergenceRow.fields` listando só os campos que diferem; linhas de outra versão não geram divergência; a contagem aparece em `Report.counts` e no manifesto

### Implementation for User Story 4

- [X] T035 [US4] Em `src/creditlens/batch/job.py`, dividir o resultado do `mapInArrow` em `results/` e `rejections/` (persistindo o DataFrame para calcular uma vez só), contar `rows_read`, `rows_written` e `rows_rejected` e agrupar `rejections_by_reason`, e tratar carteira vazia sem erro
- [X] T036 [US4] Em `src/creditlens/batch/job.py`, calcular as divergências (mesma versão, comparar score, faixa, PD e hash) e gravar `divergences/` com as colunas de `data-model.md` `DivergenceRow.fields`; em `src/creditlens/batch/publish.py` e `report.py`, incluir `rejections/`, `divergences/` e as contagens no preparo, no manifesto e em `Report.counts`
- [X] T037 [US4] Rodar `uv run pytest tests/integration/test_batch_rejections.py tests/integration/test_batch_edges.py tests/integration/test_batch_divergences.py`, ruff e mypy e corrigir (depende de T032 a T036)

**Checkpoint**: o lote resiste a dados ruins e mostra o que deixou de fora.

## Phase 7: User Story 5 - Consultas analíticas com plano de execução medido (P3)

**Goal**: consultas de ranking e exposição acumulada sobre a carteira e um relatório de ajuste com
`EXPLAIN` antes e depois.

**Independent Test**: as consultas dão o mesmo resultado com e sem índice, e o script imprime plano e tempo.

### Tests for User Story 5

- [X] T038 [P] [US5] Testar as consultas em `tests/integration/test_analytics_sql.py` com 5 mil clientes sintéticos: a linha de base e a otimizada devolvem as mesmas linhas (10 maiores perdas esperadas por faixa, com desempate por `customer_id`); a exposição acumulada por faixa termina no total da carteira; o script `--create-index` e `--drop-index` são idempotentes e o plano otimizado usa o índice

### Implementation for User Story 5

- [X] T039 [P] [US5] Criar `sql/analytics/top_expected_loss_baseline.sql` (`ROW_NUMBER() OVER (PARTITION BY band ORDER BY pd_12m * total_debt DESC, customer_id)`), `sql/analytics/top_expected_loss_optimized.sql` (`LATERAL` com `LIMIT 10` por faixa, mesma ordem) e `sql/analytics/cumulative_exposure.sql` (CTE e `SUM() OVER`)
- [X] T040 [US5] Criar `scripts/explain_portfolio.py` (`--create-index` cria `portfolio_band_loss_idx` em `(band, (pd_12m * total_debt) DESC, customer_id)`, `--drop-index` remove; roda `EXPLAIN (ANALYZE, BUFFERS)` e a consulta correspondente, imprime plano, tempo e as linhas devolvidas; lê `POSTGRES_DSN`; só biblioteca padrão e psycopg), tipado para o mypy estrito (depende de T039)
- [X] T041 [US5] Rodar `uv run pytest tests/integration/test_analytics_sql.py`, ruff e mypy e corrigir (depende de T038 a T040)

**Checkpoint**: as consultas e o script funcionam; as medições de 100 mil clientes ficam para a Polish.

## Phase 8: Polish & Cross-Cutting

- [X] T042 [P] Atualizar `README.md` com o requisito de JDK, o grupo de dependências, os comandos do lote e do gerador, o layout da saída, o relatório, as garantias de reexecução e o fato de a primeira execução baixar o driver JDBC
- [X] T043 [P] Atualizar `CLAUDE.md` (pacote `batch`, fluxo staging e troca, `manifest.json` por último, `execution_id` determinístico, `BATCH_FAIL_AT` só para testes, exceção do mypy para `pyarrow.*`, regra de que o lote só lê o Postgres e usa o `evaluate()` da API)
- [X] T044 [P] Acrescentar a seção da etapa 3 a `docs/uso-de-ia.md`, sem marcar nenhum item de revisão do autor
- [X] T045 Medir SC-001 com 100 mil clientes (`time uv run python -m creditlens.batch ...`) e SC-007 com `scripts/explain_portfolio.py`, e registrar planos, tempos e o ganho em `docs/tuning-sql.md`; se SC-001 ou SC-007 não forem atingidos, ajustar o que for preciso (partições do Spark, índice) e medir de novo
- [X] T046 Executar todos os passos de `quickstart.md` (incluindo falha injetada, trava e dados ruins), corrigir divergências entre o guia e o comportamento, e derrubar só o que foi iniciado
- [X] T047 Rodar `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest` e deixar tudo verde

## Dependencies & Execution Order

- **Setup** (T001 a T003) → **Foundational** (T004 a T010) → histórias.
- T007 depende de T006; T009 de T008; T010 de T001 e T009.
- **US1** depende só da Foundational e é o MVP. **US2** depende de US1 (reaproveita job e publicação).
  **US3** depende de US1 e US2 (a publicação já existe). **US4** depende de US1 e US2.
  **US5** é independente das demais (só precisa de T009) e pode andar em paralelo.
- T018, T024, T031, T037 e T041 fecham cada história; **Polish** vem depois de todas.
- Dentro de cada história, os testes vêm antes e devem falhar antes da implementação.

## Parallel Opportunities

- Setup: T002 e T003.
- Foundational: T004, T005, T006 e T008 em paralelo (arquivos diferentes).
- US1: T011, T012 e T013 juntos. US2: T019 e T020. US3: T025 a T028. US4: T032 a T034.
- US5 inteira em paralelo com US3 e US4 (T038 e T039 juntos).
- Polish: T042, T043 e T044.

## Implementation Strategy

1. **MVP**: Setup, Foundational e US1 (lote que recalcula e publica, com paridade de 100% com a API).
2. **Valor de negócio**: US2 entrega o relatório; neste ponto já há algo para mostrar.
3. **Confiabilidade**: US3 e US4 fecham o princípio IV e a resiliência a dados ruins.
4. **Opcional**: US5 pode ser cortada sem afetar o resto (é P3).
5. Polish mede as metas de 100 mil clientes e fecha os portões de qualidade.

## Notes

- A tabela `portfolio` e o MongoDB são só lidos pelo lote; nenhum teste pode alterá-los por meio dele.
- Dinheiro, PD e perda esperada nunca passam por `float`, nem nos testes.
- Sem commit nesta etapa, a menos que o autor peça.
