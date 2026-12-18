-- Exposição (dívida total) por faixa e acumulada da faixa A para a E.
WITH by_band AS (
    SELECT band, COUNT(*) AS customers, SUM(total_debt) AS exposure
    FROM portfolio
    GROUP BY band
)
SELECT band,
       customers,
       exposure,
       SUM(exposure) OVER (ORDER BY band) AS cumulative_exposure,
       ROUND(100 * SUM(exposure) OVER (ORDER BY band) / NULLIF(SUM(exposure) OVER (), 0), 2)
           AS cumulative_pct
FROM by_band
ORDER BY band;
