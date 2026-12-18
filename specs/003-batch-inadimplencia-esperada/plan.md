# Implementation Plan: Batch da Carteira e Relatório de Inadimplência Esperada

**Branch**: `003-batch-inadimplencia-esperada` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

## Summary

Um job PySpark local lê a tabela `portfolio` do Postgres (uma fotografia consistente), recalcula
score, faixa, PD e hash de cada cliente com o **mesmo** pacote `creditlens.scoring` da API, e grava
em Parquet, por data de referência e versão do modelo: resultados, rejeições, divergências, um
relatório de inadimplência esperada (JSON e Markdown) e o registro da execução. A publicação é por
diretório de preparo e troca, então reexecutar, reprocessar ou falhar no meio nunca deixa resultado
parcial. O lote só lê o Postgres. Um script mede o `EXPLAIN` de uma consulta analítica antes e
depois de um índice.

## Technical Context

**Language/Version**: Python 3.12; JDK 17 ou mais novo na máquina (há o 25.0.5, aceito pelo Spark 4.3)

**Primary Dependencies**: PySpark 4.3.0, PyArrow e pandas (exigido pelo `mapInArrow`) no grupo de dependências `batch`; driver JDBC
`org.postgresql:postgresql:42.7.15`, baixado pelo Spark do Maven Central na primeira execução

**Storage**: entrada, Postgres 18 (`portfolio`, só leitura); saída, Parquet em disco local
(`BATCH_OUTPUT_DIR`, fora do git)

**Testing**: pytest com Spark em modo local e Postgres real via testcontainers; testes unitários
sem Spark para validação e relatório

**Target Platform**: máquina de desenvolvimento Linux, `local[*]`; sem contêiner do lote nesta etapa

**Project Type**: pipeline batch (linha de comando) no mesmo projeto

**Performance Goals**: 100 mil clientes em até 5 minutos, incluindo a partida do Spark (SC-001)

**Constraints**: dinheiro e PD sem `float` (decimais exatos de ponta a ponta); o cálculo roda em
Python, para ser idêntico ao da API; saída determinística; credenciais fora do repositório

**Scale/Scope**: 1 comando, 1 pacote `creditlens.batch`, 1 gerador de carteira sintética, 1 script
de `EXPLAIN`; carteira de até centenas de milhares de linhas em uma máquina

Versões resolvidas em 2026-12-18; `uv.lock` fixa as exatas.

## Constitution Check

| Princípio | Situação | Como é atendido |
|---|---|---|
| I. Dados sintéticos | Passa | A carteira vem do gerador sintético com semente; nada de dado real |
| II. Contratos tipados | Passa | Dataclasses imutáveis para execução e relatório; esquemas Spark explícitos; mypy estrito |
| III. Rastreabilidade | Passa | Cada linha leva versão do modelo, hash dos dados e id da execução; o cálculo é o `evaluate()` da API; divergências contra a carteira são listadas |
| IV. Batch idempotente | Passa | Chave `(data, versão)`; publicação por troca de diretório; execução com id determinístico; contagens lidas/gravadas/rejeitadas e motivos |
| V. Testes | Passa | Integração com Postgres real e Spark local; paridade com a API em 10 mil propostas |
| VI. Observabilidade | Adiada para a etapa 4 | Só logs simples e o registro da execução; permitido pela seção de Fluxo |
| VII. Simplicidade | Passa | Sem orquestrador, Delta nem agendador; PySpark e PyArrow justificados em research.md |

Reavaliado após o design: sem violações.

## Project Structure

### Documentation (this feature)

```text
specs/003-batch-inadimplencia-esperada/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── cli.md              # comando, opções, códigos de saída, layout da saída
│   └── manifest.schema.json # registro da execução e relatório (JSON)
└── tasks.md                # criado por /speckit-tasks
```

### Source Code (repository root)

```text
src/creditlens/
├── batch/
│   ├── __main__.py         # python -m creditlens.batch
│   ├── cli.py              # argumentos, códigos de saída
│   ├── config.py           # BatchSettings: JDBC, diretório de saída (lido do ambiente)
│   ├── validate.py         # regras de data-model.md da etapa 1, linha a linha
│   ├── job.py              # leitura, mapInArrow, agregações, divisão em ok/rejeitado
│   ├── report.py           # decimais -> relatório (JSON e Markdown), sem Spark
│   ├── publish.py          # preparo, troca atômica, trava, recuperação
│   └── models.py           # ExecutionRecord, Rejection, ReportRow (dataclasses)
├── synthetic/
│   └── portfolio.py        # python -m creditlens.synthetic.portfolio: carga em volume
└── scoring/                # inalterado
sql/analytics/
├── top_expected_loss_baseline.sql
├── top_expected_loss_optimized.sql
└── cumulative_exposure.sql
scripts/explain_portfolio.py # mede EXPLAIN (ANALYZE) antes e depois do índice
docs/tuning-sql.md           # plano e tempo antes e depois
tests/
├── unit/                    # validate, report, publish (sem Spark)
└── integration/             # job completo com Spark local + Postgres
```

**Structure Decision**: o mesmo projeto único. O pacote `batch` depende de `scoring` e de leitura do
Postgres, nunca da API. `scoring` continua sem saber de Spark. O grupo de dependências `batch`
mantém Spark fora da imagem da API.

## Complexity Tracking

| Desvio | Por que é necessário | Alternativa mais simples recusada |
|---|---|---|
| PySpark para 100 mil linhas | é o objetivo declarado da etapa e do projeto | pandas ou SQL puro ignorariam o aprendizado pedido |
| Cálculo em Python dentro do Spark (`mapInArrow`) | a regra é única (princípio III) e exige o mesmo `Decimal` da API | reescrever o score em SQL/Spark criaria duas fontes de verdade |
