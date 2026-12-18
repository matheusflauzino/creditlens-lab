# Data Model

Estende `specs/001-api-scoring-credito/data-model.md`. As regras de cálculo e as validações da
etapa 1 não mudam.

## Proposal (entrada da API)

Novo campo, declarado logo depois de `requester`:

| Campo | Tipo | Regra |
|---|---|---|
| `customer_id` | texto | 1 a 64 caracteres em `[A-Za-z0-9_-]`; obrigatório; fora do hash |

## Registros

Todos são imutáveis: não há operação de alterar nem de apagar.

### ProposalRecord (coleção `proposals`)

| Campo | Tipo no MongoDB | Observação |
|---|---|---|
| `_id` | UUID | identificador da proposta |
| `customer_id` | texto | |
| `requester` | texto | quem enviou a proposta |
| `received_at` | data | UTC, truncada para milissegundos |
| `input_hash` | texto | SHA-256 dos dados financeiros |
| `data` | documento | os 8 campos financeiros; dinheiro em `Decimal128` |

Índice: `customer_id`.

### DecisionRecord (coleção `decisions`)

| Campo | Tipo no MongoDB | Observação |
|---|---|---|
| `_id` | UUID | identificador da decisão |
| `proposal_id` | UUID | proposta de origem |
| `customer_id` | texto | copiado da proposta, para a reconstrução |
| `requester` | texto | quem pediu esta avaliação |
| `evaluated_at` | data | UTC, truncada para milissegundos |
| `model_version` | texto | |
| `input_hash` | texto | |
| `score` | inteiro | 0 a 1000 |
| `band` | texto | A a E |
| `pd_12m` | `Decimal128` | 4 casas |
| `factors` | lista | até 3 itens `{code, description}` |

Índices: `(proposal_id, evaluated_at, _id)` para o histórico; `(customer_id, evaluated_at
desc, _id desc)` para a reconstrução.

### PortfolioPosition (tabela `portfolio`, Postgres)

Uma linha por cliente, atualizada a cada decisão.

| Coluna | Tipo | Regra |
|---|---|---|
| `customer_id` | `text` | chave primária |
| `proposal_id` | `uuid` | não nulo |
| `decision_id` | `uuid` | não nulo |
| `decided_at` | `timestamptz` | não nulo |
| `model_version` | `text` | não nulo |
| `score` | `integer` | de 0 a 1000 |
| `band` | `char(1)` | A a E |
| `pd_12m` | `numeric(5,4)` | de 0 a 1 |
| `monthly_income` | `numeric(14,2)` | maior que 0 |
| `total_debt` | `numeric(14,2)` | 0 ou mais |
| `monthly_debt_payment` | `numeric(14,2)` | 0 ou mais |
| `credit_history_months` | `integer` | 0 ou mais |
| `late_payments_24m` | `integer` | 0 ou mais |
| `worst_delay_days_24m` | `integer` | 0 ou mais |
| `past_defaults` | `integer` | 0 ou mais |
| `has_open_default` | `boolean` | não nulo |
| `input_hash` | `char(64)` | não nulo |

Índice: `band`. A tabela inteira é a entrada do batch da etapa 3.

**Regra de atualização**: a linha só muda se `(decided_at, decision_id)` da nova decisão for
maior que o da linha atual. A reconstrução aplica a mesma regra.

## Fluxos

**Avaliar** (`POST /v1/evaluations`): validar, calcular, gerar `proposal_id` e `decision_id`,
gravar a proposta, gravar a decisão (falha em qualquer uma: `503`), atualizar a carteira (falha:
`warning`, e a resposta segue).

**Reavaliar** (`POST /v1/proposals/{id}/evaluations`): buscar a proposta (ausente: `404`),
conferir o hash dos dados guardados, calcular com o modelo em vigor, gravar a decisão, atualizar a
carteira.

**Reconstruir** (`python -m creditlens.rebuild`): para cada cliente, ler a decisão mais recente e
a proposta correspondente no MongoDB e aplicar o upsert da carteira.
