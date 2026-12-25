CREATE TABLE etapa.classificada AS
SELECT *,
    CASE
        WHEN TRY_CAST(valor AS DECIMAL(10, 2)) IS NULL THEN 'sem valor'
        WHEN year(CAST(data AS DATE)) NOT IN (2023, 2024) THEN 'fora de 2023 e 2024'
        ELSE 'aceita'
    END AS situacao
FROM vendas_brutas;

CREATE TABLE qualidade.descarte AS
SELECT situacao, COUNT(*) AS registros FROM etapa.classificada GROUP BY situacao;
