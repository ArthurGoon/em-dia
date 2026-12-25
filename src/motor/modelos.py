"""Modelos de linguagem atrás de uma interface de um método só.

Para usar outro fornecedor, basta escrever uma classe com `nome` e `responder`. O agente
conversa em texto e JSON, então não depende do formato de ferramentas de ninguém.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Mensagem:
    papel: str  # "usuario" ou "assistente"
    texto: str


@dataclass(frozen=True)
class Saida:
    texto: str
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_usd: float = 0.0
    segundos: float = 0.0


class ModeloFalhou(RuntimeError):
    """O modelo não respondeu (rede, limite de uso, tempo esgotado)."""


class Modelo(Protocol):
    nome: str

    def responder(self, sistema: str, conversa: list[Mensagem]) -> Saida: ...


class LinhaDeComando:
    """Usa o comando `claude -p`, sem ferramentas e sem ler configuração da máquina."""

    def __init__(self, nome: str, limite_segundos: float = 120):
        self.nome = nome
        self.limite_segundos = limite_segundos

    def responder(self, sistema: str, conversa: list[Mensagem]) -> Saida:
        comando = ["claude", "-p", "--model", self.nome, "--system-prompt", sistema]
        comando += ["--tools", "", "--setting-sources", "", "--strict-mcp-config"]
        comando += ["--no-session-persistence", "--disable-slash-commands"]
        comando += ["--output-format", "json"]
        with tempfile.TemporaryDirectory() as vazia:
            try:
                processo = subprocess.run(
                    comando,
                    input=_em_um_texto(conversa),
                    capture_output=True,
                    text=True,
                    timeout=self.limite_segundos,
                    cwd=vazia,
                    check=False,
                )
            except subprocess.TimeoutExpired as erro:
                raise ModeloFalhou("tempo esgotado") from erro
        try:
            dados = json.loads(processo.stdout)
        except json.JSONDecodeError as erro:
            raise ModeloFalhou(processo.stderr.strip()[:300] or "resposta ilegível") from erro
        if dados.get("is_error"):
            raise ModeloFalhou(str(dados.get("result"))[:300])
        uso = dados["usage"]
        entrada = uso["input_tokens"] + uso.get("cache_read_input_tokens", 0)
        entrada += uso.get("cache_creation_input_tokens", 0)
        return Saida(
            dados["result"],
            entrada,
            uso["output_tokens"],
            dados.get("total_cost_usd", 0.0),
            dados.get("duration_api_ms", 0) / 1000,
        )


class API:
    """Chama a API de mensagens da Anthropic por HTTP. Lê a chave de ANTHROPIC_API_KEY."""

    def __init__(
        self,
        nome: str,
        preco_entrada: float = 0.0,  # dólares por milhão de tokens
        preco_saida: float = 0.0,
        endereco: str = "https://api.anthropic.com/v1/messages",
        limite_segundos: float = 60,
    ):
        self.nome = nome
        self.preco_entrada = preco_entrada
        self.preco_saida = preco_saida
        self.endereco = endereco
        self.limite_segundos = limite_segundos

    def responder(self, sistema: str, conversa: list[Mensagem]) -> Saida:
        papeis = {"usuario": "user", "assistente": "assistant"}
        corpo = {
            "model": self.nome,
            "max_tokens": 2000,
            "system": sistema,
            "messages": [{"role": papeis[m.papel], "content": m.texto} for m in conversa],
        }
        pedido = urllib.request.Request(
            self.endereco,
            data=json.dumps(corpo).encode(),
            headers={
                "content-type": "application/json",
                "anthropic-version": "2023-06-01",
                "x-api-key": os.environ.get("ANTHROPIC_API_KEY", ""),
            },
        )
        inicio = time.perf_counter()
        try:
            with urllib.request.urlopen(pedido, timeout=self.limite_segundos) as resposta:
                dados = json.load(resposta)
        except (urllib.error.URLError, TimeoutError) as erro:
            raise ModeloFalhou(str(erro)) from erro
        entrada, saida = dados["usage"]["input_tokens"], dados["usage"]["output_tokens"]
        return Saida(
            "".join(b["text"] for b in dados["content"] if b["type"] == "text"),
            entrada,
            saida,
            (entrada * self.preco_entrada + saida * self.preco_saida) / 1e6,
            time.perf_counter() - inicio,
        )


class Roteiro:
    """Modelo de mentira para testes: devolve respostas prontas, na ordem."""

    nome = "roteiro"

    def __init__(self, *falas: str | Callable[[list[Mensagem]], str]):
        self.falas = list(falas)
        self.vistas: list[list[Mensagem]] = []

    def responder(self, sistema: str, conversa: list[Mensagem]) -> Saida:
        self.vistas.append(list(conversa))
        if not self.falas:
            raise ModeloFalhou("o roteiro acabou")
        fala = self.falas.pop(0)
        return Saida(fala(conversa) if callable(fala) else fala, 100, 10, 0.001, 0.01)


def _em_um_texto(conversa: list[Mensagem]) -> str:
    """A linha de comando recebe um texto só, então a conversa vai com os papéis marcados."""
    if len(conversa) == 1:
        return conversa[0].texto
    partes = [f"<{m.papel}>\n{m.texto}\n</{m.papel}>" for m in conversa]
    return "\n".join(partes) + "\n\nEscreva só a próxima ação do assistente, em JSON."


def criar(nome: str) -> Modelo:
    """'api:modelo' usa a API; qualquer outro nome usa a linha de comando.

    A API não informa o custo. Sem MOTOR_PRECO_ENTRADA e MOTOR_PRECO_SAIDA (dólares por milhão
    de tokens), o registro traz os tokens e custo zero.
    """
    if nome.startswith("api:"):
        return API(
            nome.removeprefix("api:"),
            float(os.environ.get("MOTOR_PRECO_ENTRADA", 0)),
            float(os.environ.get("MOTOR_PRECO_SAIDA", 0)),
        )
    return LinhaDeComando(nome)
