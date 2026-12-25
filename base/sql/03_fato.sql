CREATE TABLE fato_carteira AS
SELECT a.data_base, a.uf, a.segmento, c.id_cliente, k.id_credito,
    -- O arquivo traz -1 quando a contagem não é informada. Somado, o -1 diminuiria o total.
    CASE WHEN a.operacoes_no_arquivo >= 0 THEN a.operacoes_no_arquivo END AS operacoes,
    a.a_vencer_ate_90, a.a_vencer_91_360, a.a_vencer_361_1080, a.a_vencer_1081_1800,
    a.a_vencer_1801_5400, a.a_vencer_acima_5400, a.carteira_a_vencer, a.vencido_15_90,
    a.vencido_acima_90, a.carteira_vencida, a.carteira_ativa, a.carteira_inadimplida,
    a.ativo_problematico
FROM etapa.classificada AS a
JOIN dim_cliente AS c
    ON c.cliente = a.cliente AND c.porte = a.porte
    AND a.cnae_ocupacao = CASE a.cliente WHEN 'PF' THEN c.ocupacao ELSE c.setor END
JOIN dim_credito AS k USING (modalidade, submodalidade, origem, indexador)
WHERE a.situacao = 'aceita'
ORDER BY a.data_base;
