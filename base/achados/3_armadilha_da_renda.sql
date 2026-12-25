-- ARMADILHA, e não achado. A taxa de quem ganha mais de 20 salários mínimos sobe muito, mas:
-- 1. metade da carteira dessa faixa é crédito rural, que puxa a taxa;
-- 2. a faixa troca de gente: em jul/2025 ela ganha R$ 156 bi de um mês para o outro, com o total
--    das pessoas físicas quase parado. Veja ferramentas/procurar_quebras.py.
-- Por isso a comparação entre faixas de renda só vale dentro da mesma data.
SELECT f.data_base, SUM(f.carteira_ativa) / 1e9 AS carteira_bi,
    100.0 * SUM(f.carteira_ativa) FILTER (WHERE k.modalidade = 'Financiamentos rurais')
        / SUM(f.carteira_ativa) AS peso_do_rural,
    100.0 * SUM(f.carteira_inadimplida) / SUM(f.carteira_ativa) AS taxa,
    100.0 * SUM(f.carteira_inadimplida) FILTER (WHERE k.modalidade <> 'Financiamentos rurais')
        / SUM(f.carteira_ativa) FILTER (WHERE k.modalidade <> 'Financiamentos rurais') AS taxa_sem_rural
FROM fato_carteira AS f
JOIN dim_cliente AS c USING (id_cliente)
JOIN dim_credito AS k USING (id_credito)
WHERE c.porte = 'Acima de 20 salários mínimos' AND f.data_base IN (DATE '2023-12-31',
    DATE '2025-06-30', DATE '2025-07-31', DATE '2026-04-30', DATE '2026-05-31', DATE '2026-10-31')
GROUP BY f.data_base
ORDER BY f.data_base
