CREATE TABLE dim_mes AS
SELECT DISTINCT data_base, year(data_base) AS ano,
    strftime(data_base, '%Y') || '-T' || quarter(data_base) AS trimestre,
    month(data_base) AS mes,
    ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
     'setembro', 'outubro', 'novembro', 'dezembro'][month(data_base)] AS nome_mes,
    strftime(data_base, '%Y-%m') AS ano_mes
FROM etapa.classificada
WHERE situacao = 'aceita'
ORDER BY data_base;

CREATE TABLE dim_uf (uf VARCHAR, estado VARCHAR, regiao VARCHAR);
INSERT INTO dim_uf VALUES
    ('AC', 'Acre', 'Norte'), ('AL', 'Alagoas', 'Nordeste'), ('AM', 'Amazonas', 'Norte'),
    ('AP', 'Amapá', 'Norte'), ('BA', 'Bahia', 'Nordeste'), ('CE', 'Ceará', 'Nordeste'),
    ('DF', 'Distrito Federal', 'Centro-Oeste'), ('ES', 'Espírito Santo', 'Sudeste'),
    ('GO', 'Goiás', 'Centro-Oeste'), ('MA', 'Maranhão', 'Nordeste'),
    ('MG', 'Minas Gerais', 'Sudeste'), ('MS', 'Mato Grosso do Sul', 'Centro-Oeste'),
    ('MT', 'Mato Grosso', 'Centro-Oeste'), ('PA', 'Pará', 'Norte'), ('PB', 'Paraíba', 'Nordeste'),
    ('PE', 'Pernambuco', 'Nordeste'), ('PI', 'Piauí', 'Nordeste'), ('PR', 'Paraná', 'Sul'),
    ('RJ', 'Rio de Janeiro', 'Sudeste'), ('RN', 'Rio Grande do Norte', 'Nordeste'),
    ('RO', 'Rondônia', 'Norte'), ('RR', 'Roraima', 'Norte'), ('RS', 'Rio Grande do Sul', 'Sul'),
    ('SC', 'Santa Catarina', 'Sul'), ('SE', 'Sergipe', 'Nordeste'), ('SP', 'São Paulo', 'Sudeste'),
    ('TO', 'Tocantins', 'Norte');

-- cnae_ocupacao guarda duas coisas diferentes conforme o cliente: aqui viram duas colunas
CREATE TABLE dim_cliente AS
WITH perfis AS (
    SELECT DISTINCT cliente, cnae_ocupacao, porte FROM etapa.classificada WHERE situacao = 'aceita'
)
SELECT row_number() OVER (ORDER BY cliente, cnae_ocupacao, porte)::SMALLINT AS id_cliente, cliente,
    CASE WHEN cliente = 'PF' THEN cnae_ocupacao ELSE 'não se aplica' END AS ocupacao,
    CASE WHEN cliente = 'PJ' THEN cnae_ocupacao ELSE 'não se aplica' END AS setor,
    porte,
    CASE porte
        WHEN 'Sem rendimento' THEN 1
        WHEN 'Até 1 salário mínimo' THEN 2
        WHEN 'Mais de 1 a 2 salários mínimos' THEN 3
        WHEN 'Mais de 2 a 3 salários mínimos' THEN 4
        WHEN 'Mais de 3 a 5 salários mínimos' THEN 5
        WHEN 'Mais de 5 a 10 salários mínimos' THEN 6
        WHEN 'Mais de 10 a 20 salários mínimos' THEN 7
        WHEN 'Acima de 20 salários mínimos' THEN 8
        WHEN 'Micro' THEN 11
        WHEN 'Pequeno' THEN 12
        WHEN 'Médio' THEN 13
        WHEN 'Grande' THEN 14
        WHEN 'Indisponível' THEN 99
    END AS ordem_porte
FROM perfis;

CREATE TABLE dim_credito AS
WITH tipos AS (
    SELECT DISTINCT modalidade, submodalidade, origem, indexador
    FROM etapa.classificada WHERE situacao = 'aceita'
)
SELECT row_number() OVER (ORDER BY modalidade, submodalidade, origem, indexador)::SMALLINT
    AS id_credito, *
FROM tipos;
