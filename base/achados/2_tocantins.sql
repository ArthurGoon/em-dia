-- Tocantins tinha a segunda menor inadimplência de pessoas físicas. Hoje tem a maior.
WITH taxas AS (
    SELECT f.uf, f.data_base,
        100.0 * SUM(f.carteira_inadimplida) / SUM(f.carteira_ativa) AS taxa,
        100.0 * SUM(f.carteira_inadimplida) FILTER (WHERE k.modalidade <> 'Financiamentos rurais')
            / SUM(f.carteira_ativa) FILTER (WHERE k.modalidade <> 'Financiamentos rurais') AS sem_rural
    FROM fato_carteira AS f
    JOIN dim_cliente AS c USING (id_cliente)
    JOIN dim_credito AS k USING (id_credito)
    WHERE c.cliente = 'PF' AND f.data_base IN (DATE '2023-12-31', DATE '2026-10-31')
    GROUP BY f.uf, f.data_base
), ordem AS (
    SELECT *, RANK() OVER (PARTITION BY data_base ORDER BY taxa DESC) AS posicao,
        RANK() OVER (PARTITION BY data_base ORDER BY sem_rural DESC) AS posicao_sem_rural
    FROM taxas
)
SELECT data_base, uf, taxa, posicao, sem_rural, posicao_sem_rural
FROM ordem WHERE uf = 'TO' ORDER BY data_base
