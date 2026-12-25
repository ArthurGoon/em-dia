import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from motor.modelos import API, LinhaDeComando, Mensagem, ModeloFalhou, criar

CONVERSA = [Mensagem("usuario", "oi"), Mensagem("assistente", "{}"), Mensagem("usuario", "e aí")]


def programa_falso(tmp_path, monkeypatch, corpo):
    """Põe um comando `claude` de mentira na frente do verdadeiro."""
    arquivo = tmp_path / "claude"
    arquivo.write_text("#!/bin/sh\n" + corpo)
    arquivo.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")


def test_linha_de_comando_le_texto_uso_e_custo(tmp_path, monkeypatch):
    resposta = {
        "is_error": False, "result": "pronto", "total_cost_usd": 0.01, "duration_api_ms": 1500,
        "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3},
    }  # fmt: skip
    copia = tmp_path / "entrada.txt"
    programa_falso(tmp_path, monkeypatch, f"cat > {copia}\necho '{json.dumps(resposta)}'\n")
    saida = LinhaDeComando("m").responder("s", CONVERSA)
    assert (saida.texto, saida.tokens_entrada, saida.tokens_saida) == ("pronto", 15, 3)
    assert (saida.custo_usd, saida.segundos) == (0.01, 1.5)
    assert "<assistente>\n{}\n</assistente>" in copia.read_text()


@pytest.mark.parametrize(
    ("corpo", "motivo"),
    [
        ("echo erro de rede >&2\n", "erro de rede"),
        ("""echo '{"is_error": true, "result": "limite de uso"}'\n""", "limite de uso"),
        ("exec sleep 5\n", "tempo esgotado"),
    ],
)
def test_linha_de_comando_que_falha(tmp_path, monkeypatch, corpo, motivo):
    programa_falso(tmp_path, monkeypatch, corpo)
    with pytest.raises(ModeloFalhou, match=motivo):
        LinhaDeComando("m", limite_segundos=1).responder("s", CONVERSA)


@pytest.fixture
def servidor():
    recebidos = []

    class Trata(BaseHTTPRequestHandler):
        def do_POST(self):
            corpo = self.rfile.read(int(self.headers["content-length"]))
            recebidos.append((dict(self.headers), json.loads(corpo)))
            codigo = 200 if self.path == "/ok" else 529
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(
                b'{"content": [{"type": "text", "text": "pronto"}], '
                b'"usage": {"input_tokens": 1000, "output_tokens": 100}}'
            )

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Trata)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", recebidos
    http.shutdown()


def test_api_manda_a_conversa_e_calcula_o_custo(servidor, monkeypatch):
    endereco, recebidos = servidor
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-de-teste")
    saida = API("m", 2, 10, endereco + "/ok").responder("regras", CONVERSA)
    assert saida.texto == "pronto"
    assert saida.custo_usd == pytest.approx(0.003)
    cabecalho, corpo = recebidos[0]
    assert {k.lower(): v for k, v in cabecalho.items()}["x-api-key"] == "chave-de-teste"
    assert corpo["system"] == "regras"
    assert [m["role"] for m in corpo["messages"]] == ["user", "assistant", "user"]


def test_api_fora_do_ar_vira_modelo_falhou(servidor):
    with pytest.raises(ModeloFalhou):
        API("m", endereco=servidor[0] + "/cheio").responder("", CONVERSA)


def test_criar_escolhe_pelo_nome():
    assert isinstance(criar("api:x"), API)
    assert isinstance(criar("x"), LinhaDeComando)
