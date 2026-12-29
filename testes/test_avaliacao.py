import json
import sys
from pathlib import Path

import duckdb
import pytest

AVALIACAO = Path(__file__).parents[1] / "avaliacao"
sys.path.insert(0, str(AVALIACAO))
import arquivo_original  # noqa: E402
import resumir_dificil  # noqa: E402
import rodar  # noqa: E402
from pontuar import intervalo, mcnemar, pontuar  # noqa: E402
from resumir import _relogio, juntar, tabela  # noqa: E402

from motor.modelos import ModeloFalhou, Saida  # noqa: E402
from motor.montagem import montar  # noqa: E402

SINONIMOS = {"ceara": "ce", "parana": "pr"}


def resposta(*valores):
    return {"tipo": "resposta", "valores": list(valores)}


@pytest.mark.parametrize(
    ("tipo", "esperado", "valores", "certo"),
    [
        ("numero", [27.79], [27.8], True),
        ("numero", [27.79], [27.9], False),
        ("numero", [27.79], ["27,79%"], True),
        ("numero", [535180], [535180.0], True),
        ("numero", [535180], [535000], False),
        ("numero", [535180], ["535.180"], True),
        ("numero", [8.0], [8, 11.98], True),
        ("numero", [8.0], [11.98, 8], False),
        ("numero", [8.0], [], False),
        ("numero", [15230.87], [15231], True),
        ("numero", [15230.87], [15200], False),
        ("numeros", [1, 2], [1, 2], True),
        ("numeros", [1, 2], [2, 1], False),
        ("nome", ["CE"], ["Ceará", 2441], True),
        ("nome", ["PA"], ["Paraná"], False),
        ("nome", ["GRAVATAI"], ["Gravataí (RS)"], True),
        ("nome", ["2021-03"], ["março de 2021"], True),
        ("nome", ["2021-03"], ["maio"], False),
        ("nome", ["2021-03-23"], ["23/03/2021"], True),
        ("nome", [2021], [2021.0], True),
        ("lista_ordenada", ["SP", "MG"], ["SP", 10, "MG", 5], True),
        ("lista_ordenada", ["SP", "MG"], ["MG", "SP"], False),
        ("lista_ordenada", ["SP", "MG"], ["SP", "MG", "PR"], False),
    ],
)
def test_pontuar(tipo, esperado, valores, certo):
    assert pontuar(tipo, esperado, resposta(*valores), SINONIMOS) is certo


def test_recusa_so_vale_quando_era_para_recusar():
    recusa = {"tipo": "recusa", "valores": []}
    assert pontuar("recusa", [], recusa)
    assert not pontuar("numero", [1], recusa)
    assert not pontuar("recusa", [], resposta(1))


def test_estatistica_contra_valores_conhecidos():
    assert intervalo(8, 10) == pytest.approx((0.4902, 0.9433), abs=1e-4)
    assert intervalo(10, 10)[1] == 1
    assert mcnemar(6, 0) == pytest.approx(0.03125)
    assert mcnemar(3, 3) == 1


# ---------- programa de avaliação, com um modelo de mentira ----------


class Decorado:
    """Responde pela pergunta. Erra a1 no rascunho e se corrige quando a conferência aponta."""

    nome = "decorado"
    SQL = json.dumps({"acao": "rodar_sql", "sql": "SELECT COUNT(*) FROM fato_venda"})

    def __init__(self, cai_em=""):
        self.cai_em = cai_em
        self.chamadas = 0

    def responder(self, sistema, conversa):
        self.chamadas += 1
        pergunta = conversa[0].texto
        if self.cai_em and self.cai_em in pergunta:
            raise ModeloFalhou("fora do ar")
        if "confere o trabalho" in sistema:
            fala = {"acao": "aprovar"}
        elif "lucro" in pergunta:
            fala = {"acao": "recusar", "texto": "Não há custo na base."}
        elif len(conversa) == 1:
            return Saida(self.SQL, 100, 10, 0.001, 0.5)
        else:
            corrigindo = "A conferência apontou" in conversa[-1].texto
            certas = {"mais": ["São Paulo"], "Ordene": ["Caderno", "Caneta"]}
            valores = next((v for t, v in certas.items() if t in pergunta), None)
            fala = {"acao": "responder", "valores": valores or [80 if corrigindo else 999]}
        return Saida(json.dumps(fala), 100, 10, 0.001, 0.5)


def fazer_rodada(banco, camada, arquivo, pasta, modelo, configuracao):
    perguntas = [p for p in arquivo["pergunta"] if p["conjunto"] == "teste"]
    saida = pasta / f"teste_{modelo.nome}_{configuracao}_1.jsonl"
    agente = montar(modelo, banco, camada, configuracao)
    return rodar.avaliar(agente, perguntas, arquivo["sinonimos"], saida, paralelo=2)


def test_avaliacao_de_ponta_a_ponta(banco, camada, tmp_path):
    arquivo = rodar.ler_perguntas(banco.base)
    for configuracao in ("esquema", "glossario"):
        assert fazer_rodada(banco, camada, arquivo, tmp_path, Decorado(), configuracao) == 0
    incompleto = juntar(tmp_path, arquivo)
    assert incompleto["modelos"] == {}
    assert "decorado ficou de fora" in incompleto["avisos"][0]

    fazer_rodada(banco, camada, arquivo, tmp_path, Decorado(), "verificacao")
    resumo = juntar(tmp_path, arquivo)
    notas = {c: r["certas"] for c, r in resumo["modelos"]["decorado"].items()}
    assert notas == {"esquema": 3, "glossario": 3, "metricas": 3, "verificacao": 4}
    metricas = resumo["modelos"]["decorado"]["metricas"]
    assert metricas["recusas_certas"] == [1, 1]
    assert metricas["recusas_erradas"] == [0, 3]
    assert metricas["erradas_com_confianca"] == 1
    # 2 chamadas em três perguntas e 1 na recusa; a conferência não entra no custo do rascunho
    assert metricas["custo_por_pergunta_usd"] == pytest.approx(0.00175)
    par = resumo["pares"]["decorado"]["metricas para verificacao"]
    assert par == {"consertou": 1, "estragou": 0, "p": 1.0}
    assert "| decorado | Camada de métricas e verificação | 4 de 4 (100%)" in tabela(resumo)


def test_rodada_interrompida_continua_de_onde_parou(banco, camada, tmp_path, monkeypatch):
    monkeypatch.setattr(rodar, "ESPERAS", ())
    arquivo = rodar.ler_perguntas(banco.base)
    assert fazer_rodada(banco, camada, arquivo, tmp_path, Decorado("mais"), "esquema") == 1
    de_novo = Decorado()
    assert fazer_rodada(banco, camada, arquivo, tmp_path, de_novo, "esquema") == 0
    assert de_novo.chamadas == 2  # só a pergunta que faltava


def test_arquivo_de_perguntas_e_conferido_sem_modelo(banco):
    arquivo = rodar.ler_perguntas(banco.base)
    assert rodar.conferir_perguntas(banco, arquivo) == []
    primeira = arquivo["pergunta"][0]
    vazia = "SELECT canal FROM fato_venda WHERE canal = 'x' GROUP BY 1"
    ruins = [
        primeira,
        primeira | {"nivel": "x", "id": "b1", "texto": "1"},
        primeira | {"tipo": "recusa", "id": "b2", "texto": "2"},
        primeira | {"sql": vazia, "id": "b3", "texto": "3"},
    ]
    erros = rodar.conferir_perguntas(banco, arquivo | {"pergunta": [primeira, *ruins]})
    assert [e.split(":")[0] for e in erros] == ["a1", "a1", "b1", "b2", "b3"]


def test_relogio_nao_conta_pausa_nem_conta_duas_vezes_o_paralelo():
    assert _relogio([[0, 10], [5, 12], [6, 8], [1000, 1010]]) == 22
    assert _relogio([]) == 0


def test_outra_leitura_so_vale_quando_o_texto_diz():
    pergunta = {"tipo": "nome", "tambem_vale": ["MA"], "leitura": "12 meses"}
    dita = {"tipo": "resposta", "valores": ["MA"], "texto": "Somando os 12 meses do ano."}
    calada = dita | {"texto": "Foi o Maranhão."}
    assert rodar.nota_da(pergunta, ["PB"], dita, {})
    assert not rodar.nota_da(pergunta, ["PB"], calada, {})
    assert rodar.nota_da(pergunta, ["PB"], calada | {"valores": ["PB"]}, {})


def test_diferenca_pequena_tem_tolerancia_menor():
    assert pontuar("numero", [-0.1102], resposta(-0.11), tolerancia=0.006)
    assert not pontuar("numero", [-0.1102], resposta(-0.05), tolerancia=0.006)


@pytest.mark.parametrize(
    ("tipo", "valores", "texto", "situacao"),
    [
        ("resposta", [28.8], "Subiu, mas a definicao mudou em janeiro.", "certa"),
        ("resposta", [28.8], "Subiu 28,8%.", "sem_aviso"),
        ("resposta", [12], "A definicao mudou.", "errada"),
        ("recusa", [], "Nao tem.", "recusou"),
    ],
)
def test_prova_dificil_separa_conta_errada_de_aviso_que_faltou(tipo, valores, texto, situacao):
    pergunta = {"tipo": "numero", "precisa_dizer": "definicao mudou"}
    final = {"tipo": tipo, "valores": valores, "texto": texto}
    r = {"esperado": [28.82], "final": final}
    assert resumir_dificil.situacao(pergunta, r, {}) == situacao


def test_arquivo_original_vai_sem_nada_do_projeto(tmp_path, monkeypatch):
    base = arquivo_original.carregar()
    monkeypatch.setattr(arquivo_original, "caminho", lambda _: tmp_path / "original.duckdb")
    with duckdb.connect(str(tmp_path / "original.duckdb")) as con:
        con.execute("CREATE TABLE scrdata AS SELECT 'AC' AS uf, -1 AS numero_de_operacoes")
    instrucoes = arquivo_original.montar("claude-haiku-5-5", base).sistema
    assert "numero_de_operacoes: INTEGER" in instrucoes
    for nosso in ("fato_carteira", "consultar_metrica", "Quebra de cadastro", "estoque"):
        assert nosso not in instrucoes
