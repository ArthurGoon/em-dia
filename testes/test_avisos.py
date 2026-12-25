"""Erros que não dão erro: filtro que não casa com nada e categoria que troca de gente."""

import sys
from pathlib import Path

import pytest
from test_base_credito import credito  # noqa: F401

from motor.base import carregar
from motor.quebras import atravessa

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ / "avaliacao"))
from pontuar import pontuar  # noqa: E402

RURAL = "SELECT SUM(k.id_credito) FROM dim_credito AS k WHERE "


FUNCOES = ["{}", "lower({})", "upper({})", "trim({})", "strip_accents({})", "CAST({} AS VARCHAR)"]


@pytest.mark.parametrize("em_volta", FUNCOES)
@pytest.mark.parametrize(
    ("filtro", "avisa"),
    [
        ("{} LIKE '%Rural%'", True),
        ("{} ILIKE '%rural%'", True),
        ("{} = 'Rural'", True),
        ("{} IN ('Rural', 'Agro')", True),
        ("{} NOT LIKE '%Rural%'", True),
        ("{} ILIKE '%rurais%'", False),
        ("{} ILIKE '%rural%' OR {} ILIKE '%rurais%'", False),
    ],
)
def test_filtro_avisa_com_funcao_em_volta_da_coluna(credito, filtro, avisa, em_volta):  # noqa: F811
    coluna = em_volta.format("k.modalidade")
    avisos = credito.consultar(RURAL + filtro.replace("{}", coluna)).avisos
    assert bool(avisos) is avisa


@pytest.mark.parametrize(
    ("filtro", "avisa"),
    [
        ("lower(k.modalidade) LIKE '%rurais%'", False),
        ("lower(k.modalidade) = 'empréstimos'", False),
        ("upper(k.modalidade) IN ('EMPRÉSTIMOS')", False),
        ("strip_accents(k.modalidade) = 'Emprestimos'", False),
        ("CAST(k.modalidade AS VARCHAR) LIKE 'Emp%'", False),
        ("lower(k.modalidade) = 'Empréstimos'", True),  # minúscula nunca é igual a maiúscula
        ("k.modalidade IN ('Empréstimos', 'Rural')", True),  # um item perdido já muda a conta
        ("contains(lower(k.modalidade), 'rural')", True),
        ("k.modalidade = 'Empréstimos'", False),
    ],
)
def test_filtro_que_nao_casa_com_nada_avisa(credito, filtro, avisa):  # noqa: F811
    avisos = credito.consultar(RURAL + filtro).avisos
    assert bool(avisos) is avisa
    assert all("não pega nada" in a for a in avisos)


def test_filtro_dentro_da_conta_e_data_e_apelido(credito):  # noqa: F811
    dentro = "SELECT COUNT(*) FILTER (WHERE uf = 'XX') AS n FROM fato_carteira"
    assert credito.consultar(dentro).avisos
    data = "SELECT COUNT(*) AS n FROM fato_carteira WHERE data_base = '1999-01-31'"
    assert not credito.consultar(data).avisos
    apelido = (
        "SELECT grupo, SUM(n) FROM (SELECT CASE WHEN uf = 'SP' THEN 'a' ELSE 'b' END AS grupo, "
        "COUNT(*) AS n FROM dim_uf GROUP BY grupo) WHERE grupo = 'nada' GROUP BY grupo"
    )
    assert not credito.consultar(apelido).avisos
    mesmo_nome = (
        "WITH x AS (SELECT CASE WHEN uf = 'SP' THEN 'paulista' ELSE 'resto' END AS uf, 1 AS n "
        "FROM dim_uf) SELECT SUM(n) AS n FROM x WHERE uf = 'paulista'"
    )
    assert not credito.consultar(mesmo_nome).avisos


def tabela(*datas):
    return {"colunas": ["d"], "linhas": [[d] for d in datas]}


@pytest.mark.parametrize(
    ("consultas", "vale"),
    [
        ([("SELECT porte WHERE d = '2025-06-30' OR d = '2025-07-31'", tabela())], True),
        ([("SELECT porte WHERE d = '2025-07-31' OR d = '2025-08-31'", tabela())], False),
        ([("SELECT porte WHERE ano IN (2024, 2025)", tabela())], True),
        ([("SELECT setor WHERE ano IN (2024, 2025)", tabela())], False),
        # duas consultas, uma de cada lado
        ([("porte 2024-12-31", tabela()), ("porte 2025-12-31", tabela())], True),
        # o período pedido é longo, mas só a última data voltou
        ([("porte BETWEEN '2025-01-01' AND '2025-12-31'", tabela("2025-12-31"))], False),
        ([("porte sem data", tabela())], False),
    ],
)
def test_comparacao_que_atravessa_quebra(consultas, vale):
    assert atravessa(consultas, "porte", ("2025-07",)) is vale


def test_alerta_da_renda_esta_na_base():
    base = carregar(RAIZ / "base")
    consultas = [("SELECT c.porte ... 2024-12-31 ... 2026-10-31", tabela())]
    assert [a for a in base.alertas if a.quebras and a.vale_para("", consultas)]


def test_conta_certa_sem_o_aviso_exigido_e_erro():
    final = {"tipo": "resposta", "valores": [2.7], "texto": "Subiu 2,7 pontos, mudou de 2,1 a 4,8."}
    assert pontuar("numero", [2.7], final)
    assert not pontuar("numero", [2.7], final, precisa_dizer="reclassific|composicao")
    final["texto"] += " A composição da faixa mudou."
    regras = {"precisa_dizer": "reclassific|composicao", "nao_pode_dizer": "banco central mudou"}
    assert pontuar("numero", [2.7], final, **regras)
    final["texto"] += " O Banco Central mudou a regra."
    assert not pontuar("numero", [2.7], final, **regras)
