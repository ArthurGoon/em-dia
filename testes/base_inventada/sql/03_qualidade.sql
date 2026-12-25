CREATE TABLE qualidade.testes AS
SELECT 'fato tem o total de vendas aceitas' AS regra,
    ABS((SELECT COUNT(*) FROM fato_venda)
      - (SELECT registros FROM qualidade.descarte WHERE situacao = 'aceita')) AS falhas
UNION ALL
SELECT 'toda data existe em dim_tempo',
    (SELECT COUNT(*) FROM fato_venda AS f ANTI JOIN dim_tempo AS t ON t.data = f.data_venda)
UNION ALL
SELECT 'nenhum valor negativo', (SELECT COUNT(*) FROM fato_venda WHERE valor < 0);
