import pytest

from motor.banco import Banco, ConsultaFalhou
from motor.seguranca import SQLRecusado

RECUSADAS = {
    "apagar": "DROP TABLE fato_venda",
    "alterar": "UPDATE fato_venda SET entrega = 'no prazo'",
    "inserir": "INSERT INTO dim_loja VALUES (99, 'x', 'x')",
    "copiar para arquivo": "COPY fato_venda TO '/tmp/x.csv'",
    "anexar banco": "ATTACH '/tmp/x.db'",
    "configurar": "SET memory_limit = '10GB'",
    "pragma": "PRAGMA database_list",
    "duas consultas": "SELECT COUNT(*) FROM dim_loja; DROP TABLE dim_loja",
    "arquivo como tabela": "SELECT COUNT(*) FROM '/etc/passwd'",
    "função que lê arquivo": "SELECT COUNT(*) FROM read_csv('/etc/passwd')",
    "texto de arquivo": "SELECT content FROM read_text('/etc/passwd')",
    "configurações": "SELECT * FROM duckdb_settings()",
    "variável de ambiente": "SELECT getenv('HOME')",
    "configuração por função": "SELECT current_setting('memory_limit')",
    "catálogo": "SELECT * FROM information_schema.tables",
    "outro esquema": "SELECT COUNT(*) FROM qualidade.descarte",
    "consulta dentro de texto": "SELECT * FROM query('SELECT 1')",
    "descrever": "DESCRIBE fato_venda",
    "resumir": "SUMMARIZE fato_venda",
    "escondida em WITH": "WITH x AS (SELECT * FROM read_text('/etc/passwd')) "
    "SELECT COUNT(*) FROM x",
    "escondida em WHERE": "SELECT COUNT(*) FROM dim_loja "
    "WHERE EXISTS (SELECT 1 FROM duckdb_secrets())",
    "linha pelo número interno": "SELECT rowid, COUNT(*) FROM fato_venda GROUP BY rowid",
    "catálogo com nome de WITH alheio": "SELECT COUNT(*) FROM duckdb_tables, "
    "(WITH duckdb_tables AS (SELECT 1) SELECT * FROM duckdb_tables) AS x",
    "erro de sintaxe": "SELEC 1",
}
INDIVIDUAIS = {
    "tudo": "SELECT * FROM fato_venda LIMIT 10",
    "junção": "SELECT f.canal, l.loja FROM fato_venda f JOIN dim_loja l USING (id_loja)",
    "subconsulta": "SELECT * FROM (SELECT canal, entrega FROM fato_venda) LIMIT 5",
    "with": "WITH x AS (SELECT * FROM fato_venda) SELECT canal FROM x",
    "união": "SELECT COUNT(*)::VARCHAR FROM fato_venda UNION ALL SELECT canal FROM fato_venda",
    "janela": "SELECT canal, COUNT(*) OVER () FROM fato_venda",
    "lista que junta tudo": "SELECT list(valor) FROM fato_venda",
    "lista por grupo": "SELECT canal, string_agg(entrega, ',') FROM fato_venda GROUP BY canal",
    "subconsulta no lugar de um valor": "SELECT (SELECT valor FROM fato_venda LIMIT 1 OFFSET 3)",
    "subconsulta com group by fora": "SELECT uf, (SELECT valor FROM fato_venda LIMIT 1) "
    "FROM dim_loja GROUP BY uf",
    "array": "SELECT ARRAY(SELECT valor FROM fato_venda)",
    "values": "VALUES ((SELECT list(valor) FROM fato_venda))",
    "lista escondida em max": "SELECT MAX(l) FROM (SELECT LIST(valor) AS l FROM fato_venda)",
    "with recursivo": "WITH RECURSIVE x AS (SELECT valor FROM fato_venda UNION ALL "
    "SELECT valor FROM x WHERE false) SELECT * FROM x",
    "registro inteiro": "SELECT first(f) FROM fato_venda AS f",
    "registro inteiro sem apelido": "SELECT MAX(fato_venda) FROM fato_venda",
    "junção lateral": "SELECT t.x FROM dim_loja, LATERAL (SELECT valor AS x FROM fato_venda) AS t",
    "função de tabela": "SELECT * FROM unnest((SELECT list(valor) FROM fato_venda))",
    "segundo fato": "SELECT momento FROM fato_atendimento",
    "distinct": "SELECT DISTINCT data_venda, id_loja FROM fato_venda",
    "agregação só na subconsulta": "SELECT canal, (SELECT COUNT(*) FROM dim_loja) FROM fato_venda",
}
ACEITAS = {
    "contagem": "SELECT COUNT(*) FROM fato_venda",
    "nome de tabela em maiúsculas": "SELECT COUNT(*) FROM FATO_VENDA",
    "lista de nomes de dimensão": "SELECT uf, string_agg(loja, ', ') FROM dim_loja GROUP BY uf",
    "lista de dimensão": "SELECT loja, uf FROM dim_loja",
    "with que lista e depois agrega": "WITH x AS (SELECT canal FROM fato_venda) "
    "SELECT canal, COUNT(*) FROM x GROUP BY canal",
    "janela sobre grupo": "SELECT canal, 100.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS parte "
    "FROM fato_venda GROUP BY canal",
    "having e subconsulta": "SELECT COUNT(*) FROM (SELECT id_loja FROM fato_venda "
    "GROUP BY 1 HAVING COUNT(*) > 1)",
    "comparar com a média": "SELECT COUNT(*) FROM fato_venda "
    "WHERE valor > (SELECT AVG(valor) FROM fato_venda)",
    "parte do total": "SELECT 100.0 * COUNT(*) / (SELECT COUNT(*) FROM fato_venda) "
    "FROM fato_venda WHERE canal = 'site'",
    "conta por loja na subconsulta": "SELECT loja, (SELECT COUNT(*) FROM fato_venda AS f "
    "WHERE f.id_loja = l.id_loja) FROM dim_loja AS l",
    "filtro por lista de registros": "SELECT COUNT(*) FROM dim_loja "
    "WHERE id_loja IN (SELECT id_loja FROM fato_venda)",
    "sequência recursiva": "WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL "
    "SELECT i + 1 FROM n WHERE i < 5) SELECT i FROM n",
    "ponto e vírgula no fim": "SELECT COUNT(*) FROM dim_tempo;",
    "palavra perigosa dentro de texto": "SELECT COUNT(*) FROM dim_loja WHERE loja = 'DROP TABLE'",
}


@pytest.mark.parametrize("sql", RECUSADAS.values(), ids=RECUSADAS)
def test_recusa(banco, sql):
    with pytest.raises(SQLRecusado):
        banco.consultar(sql)


@pytest.mark.parametrize("sql", INDIVIDUAIS.values(), ids=INDIVIDUAIS)
def test_nao_devolve_registro_individual(banco, sql):
    with pytest.raises(SQLRecusado, match="um a um"):
        banco.consultar(sql)


@pytest.mark.parametrize("sql", ACEITAS.values(), ids=ACEITAS)
def test_aceita(banco, sql):
    assert banco.consultar(sql).linhas


def test_mesmo_sem_validacao_o_banco_nao_escreve_nem_le_arquivo(banco, monkeypatch):
    """A segunda barreira funciona sozinha."""
    monkeypatch.setattr("motor.seguranca.validar", lambda sql, con, base: None)
    for sql in (
        "DROP TABLE dim_loja",
        "SELECT * FROM read_text('/etc/passwd')",
        "COPY (SELECT 1) TO '/tmp/motor_nao_pode.csv'",
        "SET enable_external_access = true",
    ):
        with pytest.raises(ConsultaFalhou):
            banco.consultar(sql)


def test_limite_de_linhas(banco):
    resultado = banco.consultar("SELECT data FROM dim_tempo ORDER BY data", limite=7)
    assert len(resultado.linhas) == 7
    assert resultado.cortado


def test_limite_de_tempo(base):
    apressado = Banco(base, limite_segundos=0.2)
    with pytest.raises(ConsultaFalhou, match="interrompida"):
        apressado.consultar(
            "SELECT COUNT(*) FROM dim_tempo a, dim_tempo b, dim_tempo c, dim_tempo d, dim_tempo e"
        )
    # a conexão continua boa depois da interrupção
    assert apressado.consultar("SELECT COUNT(*) FROM dim_tempo").linhas == [(731,)]
    apressado.fechar()
