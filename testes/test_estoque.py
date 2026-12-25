"""Quem soma carteira de vários meses tem que ser pego, e quem faz certo não pode ser incomodado."""

import pytest

from motor.estoque import soma_varios_meses

COLUNAS = ({"carteira_ativa", "carteira_inadimplida"}, {"data_base", "ano_mes"}, {"ano", "mes"})
F = "FROM fato_carteira f JOIN dim_mes m USING (data_base)"
ERRADAS = [
    "SELECT SUM(carteira_ativa) FROM fato_carteira",
    f"SELECT SUM(carteira_ativa) {F} WHERE ano=2024",
    f"SELECT ano, SUM(carteira_ativa) {F} GROUP BY ano",
    "SELECT year(data_base) a, SUM(carteira_ativa) FROM fato_carteira GROUP BY 1",
    f"SELECT 100.0*SUM(carteira_inadimplida)/SUM(carteira_ativa) {F} WHERE m.ano=2024 AND f.uf='SP'",
    f"SELECT SUM(f.carteira_ativa) {F} WHERE m.ano_mes IN ('2024-11','2024-12')",
    f"SELECT SUM(f.carteira_ativa) {F} WHERE m.ano_mes='2024-11' OR m.ano_mes='2024-12'",
    f"SELECT SUM(x) FROM (SELECT uf, SUM(carteira_ativa) x {F} WHERE ano=2024 GROUP BY uf)",
    f"WITH b AS (SELECT f.*, m.ano {F}) SELECT SUM(carteira_ativa) FROM b WHERE ano=2024",
    f"SELECT mes, SUM(carteira_ativa) {F} GROUP BY mes",
    "SELECT SUM(carteira_ativa) FROM fato_carteira WHERE data_base BETWEEN '2024-01-31' AND '2024-12-31'",
    "SELECT SUM(f.carteira_ativa) FROM fato_carteira f JOIN dim_mes m ON m.data_base=f.data_base WHERE m.ano=2024",
]
CERTAS = [
    "SELECT SUM(carteira_ativa) FROM fato_carteira WHERE data_base=DATE '2024-12-31'",
    "SELECT SUM(carteira_ativa) FROM fato_carteira WHERE data_base=(SELECT MAX(data_base) FROM dim_mes)",
    f"SELECT SUM(carteira_ativa) {F} WHERE ano_mes='2024-12' AND uf='SP'",
    f"SELECT SUM(carteira_ativa) {F} WHERE ano=2024 AND mes=12",
    f"SELECT ano_mes, SUM(carteira_ativa) {F} GROUP BY 1",
    f"SELECT m.ano_mes AS quando, SUM(carteira_ativa) {F} GROUP BY quando",
    f"SELECT ano, mes, SUM(carteira_ativa) {F} GROUP BY ano, mes",
    "SELECT AVG(t) FROM (SELECT data_base, SUM(carteira_ativa) t FROM fato_carteira GROUP BY data_base)",
    "SELECT SUM(CASE WHEN data_base='2024-12-31' THEN carteira_ativa END) - SUM(CASE WHEN data_base='2023-12-31' THEN carteira_ativa END) FROM fato_carteira",
    "SELECT SUM(carteira_ativa) FILTER (WHERE data_base='2024-12-31') FROM fato_carteira",
    "WITH u AS (SELECT MAX(data_base) d FROM fato_carteira) SELECT SUM(carteira_ativa) FROM fato_carteira, u WHERE data_base=u.d",
    "WITH u AS (SELECT MAX(data_base) AS data_base FROM dim_mes) SELECT uf, SUM(carteira_ativa) FROM fato_carteira JOIN u USING (data_base) GROUP BY uf",
    "WITH b AS (SELECT * FROM fato_carteira WHERE data_base='2024-12-31') SELECT SUM(carteira_ativa) FROM b",
    "WITH t AS (SELECT uf, SUM(carteira_ativa) carteira_ativa FROM fato_carteira WHERE data_base='2024-12-31' GROUP BY uf) SELECT SUM(carteira_ativa) FROM t",
    "SELECT m.ano, SUM(carteira_ativa) FROM fato_carteira f JOIN dim_mes m USING(data_base) WHERE f.data_base IN (SELECT MAX(data_base) FROM dim_mes GROUP BY ano) GROUP BY m.ano",
    "SELECT date_trunc('month',data_base), SUM(carteira_ativa) FROM fato_carteira GROUP BY 1",
    "SELECT strftime(data_base,'%Y-%m') x, SUM(carteira_ativa) FROM fato_carteira GROUP BY x",
    "SELECT COUNT(*) FROM dim_uf",
    "SELECT uf, MAX(carteira_ativa) FROM fato_carteira GROUP BY uf",
]


@pytest.mark.parametrize("sql", ERRADAS)
def test_soma_de_varios_meses_e_pega(sql):
    assert soma_varios_meses(sql, *COLUNAS)


@pytest.mark.parametrize("sql", CERTAS)
def test_conta_certa_passa(sql):
    assert not soma_varios_meses(sql, *COLUNAS)
