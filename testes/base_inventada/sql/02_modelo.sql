CREATE TABLE dim_tempo AS
SELECT CAST(d AS DATE) AS data, year(d) AS ano, month(d) AS mes,
    ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
     'setembro', 'outubro', 'novembro', 'dezembro'][month(d)] AS nome_mes
FROM generate_series(DATE '2023-01-01', DATE '2024-12-31', INTERVAL 1 DAY) AS s(d);

CREATE TABLE dim_loja AS
SELECT row_number() OVER (ORDER BY uf, loja) AS id_loja, loja, uf
FROM (SELECT DISTINCT loja, uf FROM etapa.classificada);

CREATE TABLE fato_venda AS
SELECT CAST(v.data AS DATE) AS data_venda, l.id_loja, v.categoria,
    COALESCE(v.canal, 'não informado') AS canal,
    CAST(v.valor AS DECIMAL(10, 2)) AS valor,
    COALESCE(v.entrega, 'sem registro') AS entrega
FROM etapa.classificada AS v JOIN dim_loja AS l USING (loja, uf)
WHERE situacao = 'aceita';

CREATE TABLE fato_atendimento AS
SELECT a.momento, CAST(a.momento AS DATE) AS dia, l.id_loja
FROM atendimentos_brutos AS a JOIN dim_loja AS l USING (loja, uf);
