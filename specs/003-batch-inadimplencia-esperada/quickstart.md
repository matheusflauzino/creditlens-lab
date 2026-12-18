# Quickstart: Batch da Carteira

Valida a etapa 3 de ponta a ponta. Contratos em [contracts/cli.md](./contracts/cli.md) e formatos
em [data-model.md](./data-model.md). Todos os dados são sintéticos.

## Pré-requisitos

- Docker, `uv` e um JDK 17 ou mais novo (`java -version`).
- `cp .env.example .env` já feito (etapa 2) e `uv sync` (instala PySpark e PyArrow).
- Só o Postgres é necessário: `docker compose up -d postgres`.

```sh
export POSTGRES_DSN="postgresql://creditlens:<senha do .env>@localhost:5432/creditlens"
export BATCH_OUTPUT_DIR=./data/batch
```

> As datas de referência não podem ser futuras. Os exemplos usam 2026-12-18 e dias anteriores; se
> rodar depois, qualquer data até hoje (UTC) serve.

## 1. Carteira sintética em volume

```sh
uv run python -m creditlens.synthetic.portfolio --customers 100000 --seed 42 --reset
```

Esperado: 100 mil linhas na tabela `portfolio` (`select count(*) from portfolio`).

## 2. Primeira execução

```sh
time uv run python -m creditlens.batch --reference-date 2026-12-18
```

Esperado (SC-001, SC-005): termina em até 5 minutos, imprime o resumo com `lidas 100000, gravadas
100000, rejeitadas 0`, e existe `data/batch/reference_date=2026-12-18/model_version=scorecard-1.0.0/`
com `results/`, `rejections/`, `divergences/`, `report.json`, `report.md` e `manifest.json`.
`report.md` mostra as 5 faixas e o total; a soma das faixas é igual ao total.

## 3. Idempotência (SC-003)

```sh
sha256sum data/batch/reference_date=2026-12-18/model_version=*/report.json > /tmp/antes.txt
uv run python -m creditlens.batch --reference-date 2026-12-18
sha256sum data/batch/reference_date=2026-12-18/model_version=*/report.json | diff - /tmp/antes.txt
```

Esperado: nenhuma diferença, nenhuma linha duplicada em `results/`, e dois arquivos em `runs/`.

## 4. Reprocessar outra data (SC-003, história 3)

```sh
uv run python -m creditlens.batch --reference-date 2026-12-17
```

Esperado: as duas datas convivem; a de 2026-12-18 não muda.

## 5. Dados ruins (SC-006)

```sh
uv run python -m creditlens.synthetic.portfolio --customers 100000 --seed 42 --invalid-rate 0.01 --reset
uv run python -m creditlens.batch --reference-date 2026-12-16
```

Esperado: `rejeitadas 1000`, `lidas = gravadas + rejeitadas`, e `rejections/` com cliente e motivo.

## 6. Migração de faixas e consistência

```sh
uv run python -m creditlens.synthetic.portfolio --customers 100000 --seed 42 --model-version scorecard-0.9.0 --reset
uv run python -m creditlens.batch --reference-date 2026-12-15
```

Esperado: o `report.md` traz a matriz de migração de faixas; `divergências 0`, porque nenhuma linha
tem a versão atual. Rodar de novo o passo 2 sobre uma carteira gerada com a versão atual também dá
`divergências 0` (SC-002).

## 7. Falha no meio

```sh
BATCH_FAIL_AT=publish uv run python -m creditlens.batch --reference-date 2026-12-18; echo $?
```

Esperado: código 1, o resultado anterior da data intacto e válido, nada novo em `.staging/` depois
do fim, e um `runs/*.json` com `status: failure`. Repetir sem a variável termina com sucesso (SC-004).

## 8. Datas e travas

```sh
uv run python -m creditlens.batch --reference-date 2999-01-01; echo $?   # 2, mensagem clara
uv run python -m creditlens.batch --reference-date 2026-12-18 &
uv run python -m creditlens.batch --reference-date 2026-12-18; echo $?   # 2 enquanto o primeiro roda
```

## 9. Ajuste de SQL (SC-007)

```sh
uv run python scripts/explain_portfolio.py --drop-index      # linha de base
uv run python scripts/explain_portfolio.py --create-index    # otimizado
```

Esperado: cada chamada imprime o plano e o tempo; as duas devolvem as mesmas linhas, e a otimizada
é pelo menos 5 vezes mais rápida. Os números vão para `docs/tuning-sql.md`.

## 10. Testes e portões

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Esperado: tudo verde (os testes do lote sobem Spark local e um Postgres em contêiner).

## Limpeza

```sh
docker compose down          # os dados do Postgres ficam no volume
rm -rf data/batch            # saída do lote
```
