-- O arquivo oficial traz tudo como texto, com vírgula decimal. Nada é descartado sem motivo.

CREATE TEMP MACRO numero(x) AS
    TRY_CAST(replace(replace(trim(x), '.', ''), ',', '.') AS DOUBLE);
CREATE TEMP MACRO texto(x) AS regexp_replace(trim(x), '\s+', ' ', 'g');

CREATE TABLE etapa.limpa AS
SELECT
    parse_filename(filename) AS arquivo,
    TRY_CAST(data_base AS DATE) AS data_base,
    texto(uf) AS uf,
    texto(segmento) AS segmento,
    texto(cliente) AS cliente,
    texto(cnae_ocupacao) AS cnae_ocupacao,
    texto(porte) AS porte,
    -- 'Financiamentos rurais (ex-financiamentos rurais e agroindustriais)' perde o parêntese
    regexp_replace(texto(modalidade), ' \(ex-.*\)$', '') AS modalidade,
    texto(submodalidade) AS submodalidade,
    texto(origem) AS origem,
    texto(indexador) AS indexador,
    TRY_CAST(numero_de_operacoes AS BIGINT) AS operacoes_no_arquivo,
    numero(a_vencer_ate_90_dias) AS a_vencer_ate_90,
    numero(a_vencer_de_91_ate_360_dias) AS a_vencer_91_360,
    numero(a_vencer_de_361_ate_1080_dias) AS a_vencer_361_1080,
    numero(a_vencer_de_1081_ate_1800_dias) AS a_vencer_1081_1800,
    numero(a_vencer_de_1801_ate_5400_dias) AS a_vencer_1801_5400,
    numero(a_vencer_acima_de_5400_dias) AS a_vencer_acima_5400,
    numero(carteira_a_vencer) AS carteira_a_vencer,
    numero(vencido_de_15_ate_90_dias) AS vencido_15_90,
    numero(vencido_acima_de_90_dias) AS vencido_acima_90,
    numero(carteira_vencida) AS carteira_vencida,
    numero(carteira_ativa) AS carteira_ativa,
    numero(carteira_inadimplencia) AS carteira_inadimplida,
    numero(ativo_problematico) AS ativo_problematico
FROM scr_bruto;

CREATE TABLE etapa.classificada AS
SELECT *,
    CASE
        WHEN data_base IS NULL THEN 'mês ilegível'
        WHEN operacoes_no_arquivo IS NULL THEN 'número de operações ilegível'
        WHEN a_vencer_ate_90 + a_vencer_91_360 + a_vencer_361_1080 + a_vencer_1081_1800
            + a_vencer_1801_5400 + a_vencer_acima_5400 + carteira_a_vencer + vencido_15_90
            + vencido_acima_90 + carteira_vencida + carteira_ativa + carteira_inadimplida
            + ativo_problematico IS NULL THEN 'valor ilegível'
        ELSE 'aceita'
    END AS situacao
FROM etapa.limpa;

DROP TABLE etapa.limpa;

CREATE TABLE qualidade.descarte AS
SELECT situacao, COUNT(*) AS registros FROM etapa.classificada GROUP BY situacao;
