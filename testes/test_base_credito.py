"""A configuração de crédito, do zip à resposta, com um arquivo inventado no formato oficial."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest
import scr_inventado as scr

from motor.banco import Banco
from motor.base import carregar
from motor.conferencia import conferir_base
from motor.metricas import CamadaMetricas, Pedido
from motor.pipeline import QualidadeReprovada, construir

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ / "avaliacao"))
import rodar  # noqa: E402


@pytest.fixture(scope="module")
def credito(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("scr")
    scr.gravar(pasta)
    base = replace(carregar(RAIZ / "base"), arquivo=pasta / "credito.duckdb")
    construir(base, pasta, memoria="500MB")
    banco = Banco(base)
    yield banco
    banco.fechar()


@pytest.fixture(scope="module")
def camada(credito):
    return CamadaMetricas(credito)


def valores(camada, *args, **kwargs):
    _, r = camada.consultar(Pedido(*args, **kwargs))
    return r


def um(camada, *args, **kwargs):
    r = valores(camada, *args, **kwargs)
    assert len(r.linhas) == 1
    return r.linhas[0][0]


def test_descricao_bate_com_o_banco(credito):
    assert conferir_base(credito) == []


def test_so_a_base_pronta_fica_na_pasta(credito):
    nomes = {a.name for a in credito.base.arquivo.parent.iterdir()}
    assert nomes == {"credito.duckdb", "scrdata_2024.zip", "scrdata_2025.zip"}


def test_saldo_do_ano_e_o_de_dezembro_e_nao_a_soma_dos_meses(camada):
    dezembro = um(camada, "carteira", filtros={"ano_mes": "2024-12"})
    novembro = um(camada, "carteira", filtros={"ano_mes": "2024-11"})
    assert novembro < dezembro
    assert um(camada, "carteira", filtros={"ano": 2024}) == dezembro
    assert um(camada, "carteira", ate="2024") == dezembro
    assert um(camada, "carteira", de="2024-11", ate="2024-12") == dezembro
    por_ano = valores(camada, "carteira", ["ano"])
    assert [linha[:2] for linha in por_ano.linhas][0] == (2024, dezembro)
    assert str(por_ano.linhas[0][2]) == "2024-12-31"


def test_sem_periodo_vale_o_ultimo_mes_e_a_data_aparece(camada):
    r = valores(camada, "carteira")
    assert r.colunas == ["carteira", "data_de_referencia"]
    assert str(r.linhas[0][1]) == "2025-01-31"


def test_serie_mensal_traz_todos_os_meses_sem_subconsulta(camada):
    sql, r = camada.consultar(Pedido("carteira", ["ano_mes"], de="2024-12"))
    assert [linha[0] for linha in r.linhas] == ["2024-12", "2025-01"]
    assert "MAX(" not in sql


def test_taxa_e_soma_dividida_por_soma(credito, camada):
    taxa = um(camada, "inadimplencia")
    sql = """
        WITH g AS (SELECT uf, SUM(carteira_inadimplida) AS ruim, SUM(carteira_ativa) AS tudo
                   FROM fato_carteira WHERE data_base = DATE '2025-01-31' GROUP BY uf)
        SELECT 100.0 * SUM(ruim) / SUM(tudo), 100.0 * AVG(ruim / tudo) FROM g"""
    certa, media_de_taxas = credito.consultar(sql).linhas[0]
    assert taxa == pytest.approx(certa)
    assert taxa != pytest.approx(media_de_taxas, abs=0.01)


def test_contagem_nao_informada_nao_diminui_o_total(camada):
    # 26 estados com mil, São Paulo com dez mil, em três dos quatro tipos de crédito
    assert um(camada, "operacoes") == 3 * 36_000
    assert um(camada, "sem_contagem") == pytest.approx(25, abs=1)


def test_nomes_saem_limpos_e_ocupacao_se_separa_de_setor(camada):
    assert "Financiamentos rurais" in camada._valores["modalidade"]
    assert "Custeio" in camada._valores["submodalidade"]
    setores = [linha[0] for linha in valores(camada, "carteira", ["setor"]).linhas]
    assert setores == ["Construção"]  # 'Não informados' e pessoa física ficam fora
    portes = [linha[0] for linha in valores(camada, "carteira", ["porte"]).linhas]
    assert portes == ["Até 1 salário mínimo", "Micro", "Grande"]


@pytest.mark.parametrize(
    ("coluna", "valor", "regra"),
    [
        ("uf", "XX", "todo estado existe"),
        ("segmento", "Loja", "todo segmento é conhecido"),
        ("carteira_ativa", "nada", "lido como número"),
        ("carteira_ativa", "1,00", "a vencer mais vencida"),
        ("numero_de_operacoes", "-7", "só o código -1"),
        ("data_base", "2025-01-15", "último dia do mês"),
    ],
)
def test_arquivo_estragado_nao_vira_base(credito, tmp_path, coluna, valor, regra):
    linha = scr._linha(scr.MESES[-1], "SP", 0)
    linha[scr.COLUNAS.index(coluna)] = valor
    scr.gravar(tmp_path, [linha])
    base = replace(credito.base, arquivo=tmp_path / "credito.duckdb")
    with pytest.raises(QualidadeReprovada, match=regra):
        construir(base, tmp_path, memoria="500MB")
    assert not base.arquivo.exists()


def test_arquivo_em_mil_reais_e_percebido(credito, tmp_path):
    scr.gravar(tmp_path, divide=1000)
    base = replace(credito.base, arquivo=tmp_path / "credito.duckdb")
    with pytest.raises(QualidadeReprovada, match="está em reais"):
        construir(base, tmp_path, memoria="500MB")


ALERTAS = {
    "soma o saldo de mais de um mês": "SELECT SUM(carteira_ativa) FROM fato_carteira",
    "média de taxas": "SELECT AVG(100.0 * carteira_inadimplida / carteira_ativa) "
    "FROM fato_carteira WHERE data_base = DATE '2024-12-31'",
    "numerador oficial": "SELECT 100.0 * SUM(vencido_acima_90) / SUM(carteira_ativa) "
    "FROM fato_carteira WHERE data_base = DATE '2024-12-31'",
    "mudou em janeiro de 2025": "SELECT data_base, SUM(ativo_problematico) FROM fato_carteira "
    "WHERE data_base IN (DATE '2024-12-31', DATE '2025-01-31') GROUP BY data_base",
}


@pytest.mark.parametrize("aviso", ALERTAS)
def test_cada_armadilha_tem_seu_alerta(credito, aviso):
    alertas = [a.texto for a in credito.base.alertas if a.vale_para(ALERTAS[aviso])]
    assert len(alertas) == 1
    assert aviso in alertas[0]


def test_nenhuma_metrica_dispara_alerta_contra_si_mesma(credito, camada):
    for chave in camada.metricas:
        for corte in ([], ["ano"], ["ano_mes"], ["uf"], ["trimestre", "cliente"]):
            sql = camada.escrever_sql(Pedido(chave, corte))
            assert [a.texto for a in credito.base.alertas if a.vale_para(sql)] == [], sql


@pytest.mark.skipif(not (RAIZ / "base" / "perguntas.toml").exists(), reason="sem perguntas")
def test_perguntas_bem_escritas(credito):
    arquivo = rodar.ler_perguntas(credito.base)
    erros = [e for e in rodar.conferir_perguntas(credito, arquivo) if "não devolve nada" not in e]
    assert erros == []
    assert {p["conjunto"] for p in arquivo["pergunta"]} == {"dev", "teste", "dificil"}
