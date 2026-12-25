-- Cada linha é uma regra. "falhas" precisa ser zero, ou o pipeline para e não publica a base.

CREATE TABLE qualidade.testes AS
WITH por_mes AS (
    SELECT data_base, COUNT(*) AS linhas, COUNT(DISTINCT uf) AS ufs, SUM(carteira_ativa) AS total
    FROM fato_carteira GROUP BY data_base
)
SELECT 'nenhuma linha se perde nem se repete nas junções' AS regra,
    ABS((SELECT COUNT(*) FROM fato_carteira)
      - (SELECT registros FROM qualidade.descarte WHERE situacao = 'aceita')) AS falhas
UNION ALL
SELECT 'todo valor do arquivo é lido como número',
    (SELECT COALESCE(SUM(registros), 0) FROM qualidade.descarte WHERE situacao <> 'aceita')
UNION ALL
SELECT 'o dinheiro do arquivo é o dinheiro da base, mês a mês',
    (SELECT COUNT(*) FROM por_mes AS p
     JOIN (SELECT data_base, SUM(carteira_ativa) AS total FROM etapa.classificada GROUP BY 1) AS b
         USING (data_base)
     WHERE ABS(p.total - b.total) > 1)
UNION ALL
SELECT 'cada mês vem de um arquivo só',
    (SELECT COUNT(*) FROM (SELECT data_base FROM etapa.classificada GROUP BY 1
     HAVING COUNT(DISTINCT arquivo) > 1))
UNION ALL
SELECT 'cada arquivo tem um mês só',
    (SELECT COUNT(*) FROM (SELECT arquivo FROM etapa.classificada GROUP BY 1
     HAVING COUNT(DISTINCT data_base) > 1))
UNION ALL
SELECT 'toda data é o último dia do mês',
    (SELECT COUNT(*) FROM dim_mes WHERE data_base <> last_day(data_base))
UNION ALL
SELECT 'nenhum mês falta entre o primeiro e o último',
    (SELECT ABS(date_diff('month', MIN(data_base), MAX(data_base)) + 1 - COUNT(*)) FROM dim_mes)
UNION ALL
SELECT 'os 27 estados aparecem em todo mês', (SELECT COUNT(*) FROM por_mes WHERE ufs <> 27)
UNION ALL
SELECT 'todo estado existe em dim_uf',
    (SELECT COUNT(*) FROM fato_carteira ANTI JOIN dim_uf USING (uf))
UNION ALL
SELECT 'cliente é PF ou PJ', (SELECT COUNT(*) FROM dim_cliente WHERE cliente NOT IN ('PF', 'PJ'))
UNION ALL
SELECT 'todo porte é conhecido', (SELECT COUNT(*) FROM dim_cliente WHERE ordem_porte IS NULL)
UNION ALL
SELECT 'todo segmento é conhecido',
    (SELECT COUNT(*) FROM (SELECT DISTINCT segmento FROM fato_carteira)
     WHERE segmento NOT IN ('Banco', 'Cooperativa', 'Financeira', 'Fintech', 'Outros',
         'Instituição de pagamento', 'Desenvolvimento/Fomento', 'Arrendamento'))
UNION ALL
SELECT 'contagem negativa é só o código -1',
    (SELECT COUNT(*) FROM etapa.classificada WHERE operacoes_no_arquivo < -1)
UNION ALL
SELECT 'nenhum saldo negativo',
    (SELECT COUNT(*) FROM fato_carteira
     WHERE LEAST(carteira_a_vencer, vencido_15_90, vencido_acima_90, carteira_ativa,
         carteira_inadimplida, ativo_problematico) < 0)
UNION ALL
SELECT 'carteira ativa é a vencer mais vencida',
    (SELECT COUNT(*) FROM fato_carteira
     WHERE ABS(carteira_a_vencer + carteira_vencida - carteira_ativa) > 0.05
        -- Uma linha do arquivo oficial de dez/2024 não fecha por R$ 3.088,53. Fica como veio.
        AND NOT (data_base = DATE '2024-12-31' AND uf = 'PR' AND segmento = 'Fintech'
            AND ABS(carteira_ativa - 338416.55) < 0.005
            AND ABS(carteira_a_vencer + carteira_vencida - carteira_ativa - 3088.53) < 0.005))
UNION ALL
SELECT 'as seis faixas somam a carteira a vencer',
    (SELECT COUNT(*) FROM fato_carteira
     WHERE ABS(a_vencer_ate_90 + a_vencer_91_360 + a_vencer_361_1080 + a_vencer_1081_1800
         + a_vencer_1801_5400 + a_vencer_acima_5400 - carteira_a_vencer) > 0.05)
UNION ALL
SELECT 'inadimplida fica entre a parcela vencida há mais de 90 dias e a carteira',
    (SELECT COUNT(*) FROM fato_carteira
     WHERE carteira_inadimplida > carteira_ativa + 0.05
        OR carteira_inadimplida < vencido_acima_90 - 0.05)
UNION ALL
SELECT 'o total do mês está em reais, na casa dos trilhões',
    (SELECT COUNT(*) FROM por_mes WHERE total NOT BETWEEN 3e12 AND 2e13);
