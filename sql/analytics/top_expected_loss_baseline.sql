-- 10 maiores perdas esperadas (PD x dívida total) por faixa.
-- Linha de base: função de janela sobre a tabela inteira (varre e ordena todas as linhas).
SELECT band, rn, customer_id, expected_default
FROM (
    SELECT band,
           customer_id,
           pd_12m * total_debt AS expected_default,
           ROW_NUMBER() OVER (
               PARTITION BY band ORDER BY pd_12m * total_debt DESC, customer_id
           ) AS rn
    FROM portfolio
) AS ranked
WHERE rn <= 10
ORDER BY band, rn;
