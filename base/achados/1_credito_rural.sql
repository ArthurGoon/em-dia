-- O crédito rural das pessoas físicas atrasava bem menos que o resto do crédito delas. Hoje atrasa mais.
SELECT CASE k.modalidade WHEN 'Financiamentos rurais' THEN 'rural' ELSE 'todo o resto' END AS credito,
    100.0 * SUM(f.carteira_inadimplida) FILTER (WHERE f.data_base = DATE '2023-12-31')
        / SUM(f.carteira_ativa) FILTER (WHERE f.data_base = DATE '2023-12-31') AS dez_2023,
    100.0 * SUM(f.carteira_inadimplida) FILTER (WHERE f.data_base = DATE '2024-12-31')
        / SUM(f.carteira_ativa) FILTER (WHERE f.data_base = DATE '2024-12-31') AS dez_2024,
    100.0 * SUM(f.carteira_inadimplida) FILTER (WHERE f.data_base = DATE '2026-10-31')
        / SUM(f.carteira_ativa) FILTER (WHERE f.data_base = DATE '2026-10-31') AS out_2026
FROM fato_carteira AS f
JOIN dim_cliente AS c USING (id_cliente)
JOIN dim_credito AS k USING (id_credito)
WHERE c.cliente = 'PF'
GROUP BY credito
ORDER BY credito
