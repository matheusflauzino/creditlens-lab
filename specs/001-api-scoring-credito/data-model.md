# Data Model

## Proposal

| Campo | Tipo | Regra |
|---|---|---|
| `requester` | texto | 1 a 100 caracteres; fora do hash |
| `monthly_income` | decimal | maior que 0 |
| `total_debt` | decimal | 0 ou mais |
| `monthly_debt_payment` | decimal | 0 ou mais; se maior que 0, `total_debt` também |
| `credit_history_months` | inteiro | 0 a 960 |
| `late_payments_24m` | inteiro | 0 a 999; atrasos acima de 30 dias |
| `worst_delay_days_24m` | inteiro | 0 a 730; 0 se não há atrasos, maior que 30 se há |
| `past_defaults` | inteiro | 0 a 999; só quitadas |
| `has_open_default` | booleano | obrigatório |

Dinheiro: texto decimal, até 14 dígitos e 2 casas. Campos extras são rejeitados.

## Modelo `scorecard-1.0.0`

`clamp(x)` limita x ao intervalo de 0 a 1. `r = monthly_debt_payment / monthly_income`;
`l = total_debt / (12 * monthly_income)`.

| Código | Penalidade em pontos | Texto do fator |
|---|---|---|
| `COMMITMENT` | `300 * clamp((r - 0.2) / 0.8)` | Parcelas comprometem muito a renda |
| `LEVERAGE` | `150 * clamp((l - 0.5) / 2.5)` | Dívida total alta para a renda |
| `SHORT_HISTORY` | `100 * clamp((60 - meses) / 60)` | Histórico curto |
| `LATE_PAYMENTS` | `min(atrasos * 60, 200)` | Atrasos recentes |
| `WORST_DELAY` | `150 * clamp(dias / 180)` | Atraso longo |
| `PAST_DEFAULTS` | `min(quitadas * 100, 200)` | Inadimplências anteriores |

Cada penalidade é arredondada (meio para cima). `score = max(0, 1000 - soma)`.

Tetos, aplicados depois:

| Código | Condição | Teto | Texto do fator |
|---|---|---|---|
| `OPEN_DEFAULT` | inadimplência em aberto | 349 (faixa E) | Inadimplência em aberto |
| `PAYMENT_EXCEEDS_INCOME` | `r > 1` | 499 (faixa D ou E) | Parcelas maiores que a renda |

**Fatores** (até 3): primeiro os tetos cujas condições se aplicam, na ordem da tabela; depois as
penalidades maiores que 0, da maior para a menor, com empate pela ordem da tabela.

**Faixas**: A 800–1000, B 650–799, C 500–649, D 350–499, E 0–349.

**PD**: ver `research.md`.

## Decision

| Campo | Conteúdo |
|---|---|
| `decision_id` | UUID v4 |
| `requester` | copiado da proposta |
| `evaluated_at` | data e hora UTC |
| `model_version` | `scorecard-1.0.0` |
| `input_hash` | SHA-256 em hexadecimal |
| `score`, `band`, `pd_12m` | resultado; `pd_12m` é texto decimal |
| `factors` | lista de `{code, description}` |
| `disclaimer` | aviso de resultado ilustrativo |

A decisão não muda depois de criada e não é gravada nesta etapa.
