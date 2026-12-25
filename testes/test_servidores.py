import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from motor.mcp import Servidor
from motor.modelos import ModeloFalhou, Roteiro

RAIZ = Path(__file__).parents[1]


def chamar(servidor, nome, **argumentos):
    pedido = {"jsonrpc": "2.0", "id": 1, "method": "tools/call"}
    pedido["params"] = {"name": nome, "arguments": argumentos}
    return servidor.atender(pedido)


def test_mcp_conversa_por_entrada_e_saida(base):
    """Sobe o processo de verdade e faz a sequência que um cliente faz."""
    mensagens = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-03-26", "capabilities": {}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "consultar_metrica",
                    "arguments": {"metrica": "vendas", "filtros": {"uf": "PR"}}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "rodar_sql", "arguments": {"sql": "DROP TABLE dim_loja"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "nao/existe"},
    ]  # fmt: skip
    entrada = "\n".join([*map(json.dumps, mensagens), "isto não é json", ""])
    processo = subprocess.run(
        [sys.executable, "-m", "motor.mcp"],
        input=entrada, capture_output=True, text=True, timeout=60, check=True,
        env=os.environ | {"MOTOR_BASE": str(base.pasta), "MOTOR_ARQUIVO": str(base.arquivo),
                          "PYTHONPATH": str(RAIZ / "src")},
    )  # fmt: skip
    respostas = {r["id"]: r for r in map(json.loads, processo.stdout.splitlines())}
    assert len(respostas) == 6  # a notificação não tem resposta
    assert respostas[1]["result"]["protocolVersion"] == "2025-03-26"
    nomes = [f["name"] for f in respostas[2]["result"]["tools"]]
    assert nomes == ["ver_esquema", "listar_metricas", "consultar_metrica", "rodar_sql"]
    assert respostas[3]["result"]["content"][0]["text"].endswith("vendas\n30")
    assert respostas[4]["result"]["isError"] is True
    assert respostas[5]["error"]["code"] == -32601
    assert respostas[None]["error"]["code"] == -32700


def test_mcp_argumento_errado_vira_erro_legivel(banco):
    servidor = Servidor(banco)
    for argumentos in ({"metrica": "xyz"}, {"metrica": "vendas", "inventado": 1}, {}):
        assert chamar(servidor, "consultar_metrica", **argumentos)["result"]["isError"]
    assert chamar(servidor, "apagar")["error"]["code"] == -32602
    assert servidor.atender([1, 2])["error"]["code"] == -32600


# ---------- API ----------

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from motor.api import criar_app  # noqa: E402


@pytest.fixture
def cliente(banco):
    def montar(*falas):
        return TestClient(criar_app(banco, Roteiro(*falas)))

    return montar


def test_api_saude_e_catalogo(cliente):
    api = cliente()
    assert api.get("/saude").json()["registros"] == {"fato_venda": 80, "fato_atendimento": 5}
    assert "atraso" in api.get("/metricas").json()["metricas"]
    assert "fato_venda" in api.get("/esquema").json()


def test_api_metrica(cliente):
    api = cliente()
    corpo = {"metrica": "vendas", "filtros": {"uf": "PR"}}
    assert api.post("/metricas/consulta", json=corpo).json()["linhas"] == [[30]]
    for ruim in (
        {"metrica": "x"},
        {"metrica": "vendas", "de": "ontem"},
        {"metrica": "vendas", "z": 1},
    ):
        assert api.post("/metricas/consulta", json=ruim).status_code == 422


def test_api_sql_recusa_escrita(cliente):
    api = cliente()
    assert api.post("/sql", json={"sql": "SELECT COUNT(*) FROM dim_tempo"}).json()["linhas"] == [
        [731]
    ]
    resposta = api.post("/sql", json={"sql": "DELETE FROM dim_tempo"})
    assert resposta.status_code == 422
    assert "SELECT" in resposta.json()["detail"]


def test_api_perguntar(cliente):
    api = cliente(
        '{"acao": "consultar_metrica", "metrica": "vendas", "filtros": {"ano": 2023}}',
        '{"acao": "responder", "valores": [12], "texto": "Foram 12."}',
    )
    resposta = api.post("/perguntar", json={"pergunta": "Quantas em 2023?"}).json()
    assert (resposta["tipo"], resposta["valores"]) == ("resposta", [12])
    assert "t.ano = 2023" in resposta["sql"]
    assert api.post("/perguntar", json={"pergunta": "a" * 601}).status_code == 422


def test_api_modelo_fora_do_ar_da_503_e_libera_a_vaga(cliente):
    def cair(_):
        raise ModeloFalhou("fora")

    api = cliente(*[cair] * 4)
    codigos = [api.post("/perguntar", json={"pergunta": "Quantas?"}).status_code for _ in range(4)]
    assert codigos == [503] * 4
