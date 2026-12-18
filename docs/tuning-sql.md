# Ajuste de SQL com EXPLAIN: de 531 ms para 1,8 ms

Consulta de negócio: **as 10 maiores perdas esperadas (PD × dívida total) de cada faixa**, sobre a
tabela `portfolio`. Medido em 2026-12-18, Postgres 18 em contêiner, **100 mil clientes sintéticos**
(`python -m creditlens.synthetic.portfolio --customers 100000 --seed 42`), 5 execuções por
consulta, planos com `EXPLAIN (ANALYZE, BUFFERS)`. Reprodução:
`uv run python scripts/explain_portfolio.py --drop-index` e `--create-index`.

## Antes: função de janela sobre a tabela inteira

`sql/analytics/top_expected_loss_baseline.sql` numera as linhas de cada faixa com
`ROW_NUMBER() OVER (PARTITION BY band ORDER BY pd_12m * total_debt DESC, customer_id)` e filtra
`rn <= 10`.

```text
Incremental Sort  (actual time=603.512..612.488 rows=50)
  ->  WindowAgg  (actual time=555.491..612.353 rows=50)
        Run Condition: (row_number() OVER w1 <= 10)
        ->  Sort  (actual time=555.461..593.378 rows=100000)
              Sort Key: band, ((pd_12m * total_debt)) DESC, customer_id
              Sort Method: external merge  Disk: 3136kB
              ->  Seq Scan on portfolio  (actual time=0.095..69.602 rows=100000)
Execution Time: 614.964 ms
```

Para devolver 50 linhas, o banco lê as 100 mil, ordena todas (em disco, porque passam do
`work_mem`) e só então descarta quase tudo. **Melhor tempo: 530,74 ms; mediana 563,84 ms.**

## Depois: índice de expressão e `LATERAL` com `LIMIT`

Índice criado por `scripts/explain_portfolio.py --create-index` (e não pelo esquema da aplicação):

```sql
CREATE INDEX portfolio_band_loss_idx
    ON portfolio (band, ((pd_12m * total_debt)) DESC, customer_id);
```

`sql/analytics/top_expected_loss_optimized.sql` percorre as 5 faixas e, para cada uma, pede só as
10 primeiras linhas na ordem do índice (`CROSS JOIN LATERAL (... ORDER BY ... LIMIT 10)`).

```text
Incremental Sort  (actual time=0.785..0.801 rows=50)
  ->  WindowAgg  (actual time=0.720..0.749 rows=50)
        ->  Sort  (actual time=0.707..0.712 rows=50)
              ->  Nested Loop  (actual time=0.233..0.668 rows=50)
                    ->  Values Scan on "*VALUES*"  (rows=5)
                    ->  Limit  (actual time=0.098..0.128 rows=10 loops=5)
                          ->  Index Scan using portfolio_band_loss_idx on portfolio p
                                Index Cond: (band = "*VALUES*".column1)
Execution Time: 0.854 ms
```

Só 50 entradas do índice são lidas (57 buffers contra 2816). **Melhor tempo: 1,80 ms; mediana
1,97 ms.**

## Resultado

| | Plano (`Execution Time`) | Melhor de 5 | Mediana de 5 | Buffers |
|---|---:|---:|---:|---:|
| Antes (janela, sem índice) | 614,96 ms | 530,74 ms | 563,84 ms | 2816 hits + disco temporário |
| Depois (`LATERAL` + índice) | 0,85 ms | 1,80 ms | 1,97 ms | 57 hits + 8 leituras |
| Ganho | ~720× | ~295× | ~286× | |

Meta SC-007 (pelo menos 5 vezes): **atingida**. O teste
`tests/integration/test_analytics_sql.py` garante que as duas consultas devolvem as mesmas 50 linhas,
com e sem índice, com desempate por `customer_id`.

## O que ficou de lição

- O custo vinha de ordenar a tabela inteira para usar 50 linhas; o plano mostrava isso em
  `Sort Method: external merge  Disk`.
- Um índice só ajuda se a consulta pedir a ordem dele: com a função de janela, o índice não muda o
  plano; foi preciso reescrever em `LATERAL` + `LIMIT` para o banco parar cedo.
- O índice de expressão `(pd_12m * total_debt)` precisa ser escrito igual na consulta.
- Custo do índice: escrita um pouco mais lenta na tabela, aceitável porque a carteira é uma linha por
  cliente, e o lote só lê.
