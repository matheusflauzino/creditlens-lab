# Contrato: linha de comando do lote

## Comandos

```text
python -m creditlens.batch --reference-date YYYY-MM-DD [--output-dir DIR]
python -m creditlens.synthetic.portfolio --customers N [--seed S] [--invalid-rate R]
                                         [--model-version V] [--reset]
python scripts/explain_portfolio.py [--create-index | --drop-index]
```

### `creditlens.batch`

| Opção | Obrigatória | Significado |
|---|---|---|
| `--reference-date` | sim | data de referência, ISO 8601, não pode ser futura (UTC) |
| `--output-dir` | não | substitui `BATCH_OUTPUT_DIR` |

Variáveis de ambiente (nunca versionadas; modelo em `.env.example`):

| Variável | Uso |
|---|---|
| `POSTGRES_DSN` | já existe; o lote converte para a URL JDBC |
| `BATCH_OUTPUT_DIR` | raiz da saída; padrão `./data/batch` (ignorada pelo git) |
| `JAVA_HOME` | JDK 17 ou mais novo, se não estiver no `PATH` |
| `BATCH_FAIL_AT` | só para testes: `publish` faz o lote falhar logo antes da troca de diretório |

### Códigos de saída

| Código | Quando |
|---|---|
| 0 | sucesso (inclusive carteira vazia ou toda rejeitada) |
| 1 | falha na execução; resultado anterior da chave intacto; tentativa registrada em `runs/` |
| 2 | recusado antes de começar: data inválida ou futura, execução concorrente na mesma chave, configuração ausente |

### Saída padrão

Uma linha final de resumo, por exemplo:
`execução 2026-12-18_scorecard-1.0.0_ab12cd34ef56: lidas 100000, gravadas 99000, rejeitadas 1000, divergências 0`.
Mensagens de erro vão para o `stderr`, em português.

## Garantias

- A tabela `portfolio` e o MongoDB nunca são alterados.
- Reexecutar com a mesma fotografia deixa `results/`, `rejections/`, `divergences/`, `report.json`
  e `report.md` com o mesmo conteúdo; só `manifest.json` e `runs/` mudam (horários).
- O diretório da chave aparece por inteiro ou não aparece.

## Formato dos arquivos JSON

`manifest.json` segue `manifest.schema.json`; `report.json` segue `$defs/Report` do mesmo arquivo.
