-- Mesma resposta da linha de base, mas com LATERAL + LIMIT por faixa.
-- Com o índice portfolio_band_loss_idx (band, pd_12m * total_debt DESC, customer_id), cada faixa
-- lê só as 10 primeiras entradas do índice, em vez de ordenar a tabela inteira.
SELECT t.band,
       ROW_NUMBER() OVER (PARTITION BY t.band ORDER BY t.expected_default DESC, t.customer_id) AS rn,
       t.customer_id,
       t.expected_default
FROM (VALUES ('A'::char(1)), ('B'::char(1)), ('C'::char(1)), ('D'::char(1)), ('E'::char(1)))
         AS bands (band)
CROSS JOIN LATERAL (
    SELECT p.band, p.customer_id, p.pd_12m * p.total_debt AS expected_default
    FROM portfolio AS p
    WHERE p.band = bands.band
    ORDER BY p.pd_12m * p.total_debt DESC, p.customer_id
    LIMIT 10
) AS t
ORDER BY t.band, rn;
