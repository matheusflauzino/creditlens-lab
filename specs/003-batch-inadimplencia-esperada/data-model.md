# Modelo de Dados: Batch da Carteira

Dinheiro, PD e inadimplência esperada são **decimais exatos** em todo o caminho (`Decimal` em
Python, `DecimalType` no Spark, `decimal128` no Arrow); nada passa por `float`. As regras de
validade das linhas de entrada vêm de `specs/001-api-scoring-credito/data-model.md`, que continua
sendo a fonte canônica.

## Entrada: PortfolioPosition (tabela `portfolio`, só leitura)

Definida em `specs/002-persistencia-auditoria/data-model.md`. O lote lê todas as colunas.

## Layout de saída

```text
$BATCH_OUTPUT_DIR/
├── reference_date=2026-12-18/
│   └── model_version=scorecard-1.0.0/     # uma chave (data, versão): no máximo um resultado válido
│       ├── results/        # Parquet, ordenado por customer_id
│       ├── rejections/     # Parquet
│       ├── divergences/    # Parquet
│       ├── report.json
│       ├── report.md
│       └── manifest.json   # escrito por último; sua existência torna o resultado válido
├── runs/                   # um JSON por tentativa (sucesso ou falha), nunca sobrescrito
├── .staging/               # preparo; apagado ao iniciar se sobrou de uma falha
├── .trash/                 # resultado antigo durante a troca
└── .locks/                 # uma trava por chave
```

## ExecutionRecord (`manifest.json` e `runs/*.json`)

| Campo | Tipo | Regra |
|---|---|---|
| `execution_id` | texto | `<data>_<versão>_<12 hex da impressão>`; determinístico |
| `reference_date` | data ISO | não pode ser futura |
| `model_version` | texto | `MODEL_VERSION` do pacote `scoring` |
| `snapshot_fingerprint` | 64 hex | SHA-256 das linhas `customer_id:decision_id` ordenadas |
| `status` | `success` ou `failure` | só `success` cria o diretório da chave |
| `started_at`, `finished_at` | data-hora UTC | só aqui há horário; resultados e relatório não têm |
| `rows_read` | inteiro | linhas da fotografia |
| `rows_written` | inteiro | linhas em `results/` |
| `rows_rejected` | inteiro | linhas em `rejections/`; `rows_read = rows_written + rows_rejected` |
| `divergences` | inteiro | linhas em `divergences/` |
| `rejections_by_reason` | mapa texto -> inteiro | motivos e contagens |
| `error` | texto ou nulo | preenchido quando `status = failure` |

## ResultRow (`results/`)

| Coluna | Tipo | Regra |
|---|---|---|
| `execution_id` | texto | igual ao do manifesto |
| `reference_date` | data | igual ao do manifesto |
| `customer_id` | texto | chave; única no resultado |
| `model_version` | texto | versão que calculou |
| `score` | inteiro | 0 a 1000, de `evaluate()` |
| `band` | texto | A a E, de `evaluate()` |
| `pd_12m` | `decimal(5,4)` | de `evaluate()` |
| `input_hash` | texto de 64 hex | de `evaluate()` |
| `exposure` | `decimal(14,2)` | `total_debt` da carteira |
| `expected_default` | `decimal(19,6)` | `pd_12m * exposure` |
| `stored_model_version` | texto | versão que a carteira tinha |
| `stored_band` | texto | faixa que a carteira tinha |

## RejectionRow (`rejections/`)

| Coluna | Tipo | Regra |
|---|---|---|
| `execution_id`, `reference_date`, `customer_id` | como acima | |
| `reason` | texto | regras violadas, separadas por `; `, em português |

Motivos possíveis: `<campo> fora da faixa`, `monthly_income deve ser maior que 0`,
`monthly_debt_payment só pode ser maior que 0 se total_debt também for`,
`worst_delay_days_24m deve ser 0 quando late_payments_24m é 0`,
`worst_delay_days_24m deve ser maior que 30 quando há atrasos`.

## DivergenceRow (`divergences/`)

Só para clientes com `stored_model_version = model_version`.

| Coluna | Tipo |
|---|---|
| `execution_id`, `reference_date`, `customer_id` | como acima |
| `fields` | texto, lista de `score`, `band`, `pd_12m`, `input_hash` que diferem |
| `stored_score`, `score` | inteiro |
| `stored_band`, `band` | texto |
| `stored_pd_12m`, `pd_12m` | `decimal(5,4)` |
| `stored_input_hash`, `input_hash` | texto |

## Report (`report.json`, espelhado em `report.md`)

| Campo | Regra |
|---|---|
| `execution_id`, `reference_date`, `model_version`, `snapshot_fingerprint` | como no manifesto |
| `counts` | `rows_read`, `rows_written`, `rows_rejected`, `divergences` |
| `bands` | sempre 5 itens, A a E, mesmo vazios: `customers`, `exposure`, `avg_pd_12m`, `expected_default` |
| `total` | mesma forma; cada campo é a soma das faixas (a PD média é recalculada sobre o total) |
| `migration` | lista de `{from_band, to_band, customers}`; só linhas com mudança de faixa, e só quando a versão da carteira difere da do lote |
| `disclaimer` | texto de dados sintéticos e resultado ilustrativo |

`avg_pd_12m` é a soma das PD dividida pelo número de clientes, com 4 casas e meio para cima; faixa
vazia mostra `0.0000`. `expected_default` é a soma exata dos valores por cliente (6 casas).
`report.json` não contém horário.

## Estados de uma chave `(data, versão)`

```text
sem resultado --sucesso--> válido (manifest existe)
válido --reexecução, mesma fotografia--> válido, bytes de dados iguais
válido --reexecução, fotografia nova--> válido, substituído por inteiro
qualquer --falha em qualquer ponto--> inalterado (o preparo é descartado)
```
