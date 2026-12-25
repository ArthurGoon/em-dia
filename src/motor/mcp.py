"""Servidor MCP por entrada e saída padrão: qualquer cliente MCP pode consultar a base.

O protocolo é JSON-RPC 2.0, uma mensagem por linha. As ferramentas são as mesmas do agente,
com as mesmas travas. Nada além das mensagens pode ir para a saída padrão.

    {"mcpServers": {"motor": {"command": "python", "args": ["-m", "motor.mcp"]}}}
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any, TextIO

from motor import esquema
from motor.banco import Banco, ConsultaFalhou
from motor.base import carregar
from motor.metricas import CamadaMetricas, Pedido, PedidoInvalido
from motor.seguranca import SQLRecusado

VERSOES = ("2025-06-18", "2025-03-26", "2024-11-05")
PARSE, INVALIDO, SEM_METODO, PARAMETRO = -32700, -32600, -32601, -32602


class Servidor:
    def __init__(self, banco: Banco):
        self.banco = banco
        self.camada = CamadaMetricas(banco)
        self.ferramentas: dict[str, tuple[Callable[[dict], str], dict]] = {
            "ver_esquema": (self._ver_esquema, self._ficha_esquema()),
            "listar_metricas": (lambda _: self.camada.catalogo(), self._ficha_catalogo()),
            "consultar_metrica": (self._consultar_metrica, self._ficha_metrica()),
            "rodar_sql": (self._rodar_sql, self._ficha_sql()),
        }

    # ---------- protocolo ----------

    def atender(self, mensagem: Any) -> dict | None:
        """Recebe uma mensagem e devolve a resposta, ou None para notificação."""
        if not isinstance(mensagem, dict) or mensagem.get("jsonrpc") != "2.0":
            return _erro(None, INVALIDO, "Mensagem fora do padrão JSON-RPC 2.0.")
        codigo, metodo = mensagem.get("id"), mensagem.get("method")
        if codigo is None:
            return None
        parametros = mensagem.get("params") or {}
        if metodo == "initialize":
            pedida = parametros.get("protocolVersion")
            return _ok(
                codigo,
                {
                    "protocolVersion": pedida if pedida in VERSOES else VERSOES[0],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": self.banco.base.nome, "version": "1.0.0"},
                    "instructions": f"{self.banco.base.descricao} "
                    "Prefira consultar_metrica; use rodar_sql para o que ela não calcula.",
                },
            )
        if metodo == "ping":
            return _ok(codigo, {})
        if metodo == "tools/list":
            fichas = [{"name": nome, **ficha} for nome, (_, ficha) in self.ferramentas.items()]
            return _ok(codigo, {"tools": fichas})
        if metodo == "tools/call":
            return self._chamar(codigo, parametros)
        return _erro(codigo, SEM_METODO, f"Método desconhecido: {metodo}")

    def _chamar(self, codigo: Any, parametros: dict) -> dict:
        nome = parametros.get("name")
        if nome not in self.ferramentas:
            return _erro(codigo, PARAMETRO, f"Ferramenta desconhecida: {nome}")
        funcao, _ = self.ferramentas[nome]
        try:
            texto, falhou = funcao(parametros.get("arguments") or {}), False
        except (SQLRecusado, ConsultaFalhou, PedidoInvalido, TypeError, ValueError) as erro:
            texto, falhou = str(erro), True
        return _ok(codigo, {"content": [{"type": "text", "text": texto}], "isError": falhou})

    # ---------- ferramentas ----------

    def _ver_esquema(self, args: dict) -> str:
        if args.get("tabela") and args.get("coluna"):
            return esquema.valores(
                self.banco, args["tabela"], args["coluna"], args.get("contem", "")
            )
        return esquema.descrever(self.banco.base, args.get("tabela"))

    def _consultar_metrica(self, args: dict) -> str:
        sql, resultado = self.camada.consultar(Pedido(**args))
        return f"SQL\n{sql}\n\nRESULTADO\n{resultado.como_texto(200)}"

    def _rodar_sql(self, args: dict) -> str:
        return self.banco.consultar(str(args.get("sql", ""))).como_texto(200)

    # ---------- fichas ----------

    @staticmethod
    def _ficha_esquema() -> dict:
        texto = {"type": "string"}
        return {
            "description": "Explica as tabelas e colunas. Com tabela e coluna, lista os valores.",
            "inputSchema": {
                "type": "object",
                "properties": {"tabela": texto, "coluna": texto, "contem": texto},
            },
            "annotations": {"readOnlyHint": True},
        }

    @staticmethod
    def _ficha_catalogo() -> dict:
        return {
            "description": "Lista as métricas com a definição oficial e as dimensões de corte.",
            "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"readOnlyHint": True},
        }

    def _ficha_metrica(self) -> dict:
        dimensao = {"type": "string", "enum": list(self.banco.base.dimensoes)}
        return {
            "description": "Calcula uma métrica com a definição oficial e mostra o SQL usado.",
            "inputSchema": {
                "type": "object",
                "required": ["metrica"],
                "properties": {
                    "metrica": {"type": "string", "enum": list(self.camada.metricas)},
                    "agrupar_por": {"type": "array", "items": dimensao},
                    "filtros": {
                        "type": "object",
                        "description": 'dimensão: valor ou lista, como {"ano": 2024}',
                    },
                    "de": {"type": "string", "description": "AAAA, AAAA-MM ou AAAA-MM-DD"},
                    "ate": {"type": "string", "description": "AAAA, AAAA-MM ou AAAA-MM-DD"},
                    "ordem": {"type": "string", "enum": ["natural", "maior", "menor"]},
                    "limite": {"type": "integer", "minimum": 1, "maximum": 200},
                    "minimo": {"type": "integer", "minimum": 0},
                },
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": True},
        }

    @staticmethod
    def _ficha_sql() -> dict:
        return {
            "description": "Roda um SELECT agregado em DuckDB, só leitura, até 200 linhas.",
            "inputSchema": {
                "type": "object",
                "required": ["sql"],
                "properties": {"sql": {"type": "string"}},
            },
            "annotations": {"readOnlyHint": True},
        }


def _ok(codigo: Any, resultado: dict) -> dict:
    return {"jsonrpc": "2.0", "id": codigo, "result": resultado}


def _erro(codigo: Any, numero: int, texto: str) -> dict:
    return {"jsonrpc": "2.0", "id": codigo, "error": {"code": numero, "message": texto}}


def servir(servidor: Servidor, entrada: TextIO, saida: TextIO) -> None:
    for linha in entrada:
        if not linha.strip():
            continue
        try:
            resposta = servidor.atender(json.loads(linha))
        except json.JSONDecodeError:
            resposta = _erro(None, PARSE, "JSON ilegível.")
        if resposta is not None:
            saida.write(json.dumps(resposta, ensure_ascii=False) + "\n")
            saida.flush()


def main() -> None:
    servir(Servidor(Banco(carregar())), sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
