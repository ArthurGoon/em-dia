"""Acesso ao DuckDB: leitura apenas, com limite de linhas e de tempo."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal

import duckdb

from motor import filtros, seguranca
from motor.base import Base
from motor.config import LIMITE_LINHAS, LIMITE_SEGUNDOS


class ConsultaFalhou(RuntimeError):
    """O banco recusou ou interrompeu a consulta. A mensagem é curta e segura de mostrar."""


@dataclass(frozen=True)
class Resultado:
    colunas: list[str]
    linhas: list[tuple]
    cortado: bool = False
    segundos: float = 0.0
    avisos: list[str] = field(default_factory=list)

    def como_texto(self, maximo: int = 40) -> str:
        """Tabela compacta para o modelo ler."""
        if not self.linhas:
            return "(nenhuma linha)"
        corpo = [" | ".join(self.colunas)]
        corpo += [" | ".join(_celula(v) for v in linha) for linha in self.linhas[:maximo]]
        if len(self.linhas) > maximo or self.cortado:
            corpo.append(f"... mostrando {min(maximo, len(self.linhas))} linhas; há mais")
        return "\n".join(corpo)


def _celula(valor: object) -> str:
    if valor is None:
        return "nulo"
    if isinstance(valor, float):
        return f"{valor:.6g}" if abs(valor) < 1000 else f"{valor:.2f}"  # dinheiro com centavos
    return str(valor)


def _sem_decimal(valor: object) -> object:
    """Valor em DECIMAL (dinheiro) sai como número comum, para o JSON e para as contas."""
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, tuple | list):
        return type(valor)(_sem_decimal(v) for v in valor)
    return valor


class Banco:
    """Uma conexão de leitura compartilhada. Cada consulta usa um cursor próprio."""

    def __init__(self, base: Base, limite_segundos: float = LIMITE_SEGUNDOS):
        if not base.arquivo.exists():
            raise FileNotFoundError(
                f"Base não encontrada em {base.arquivo}. Rode o pipeline primeiro."
            )
        self.base = base
        self.limite_segundos = limite_segundos
        self._con = duckdb.connect(
            str(base.arquivo),
            read_only=True,
            config={
                "enable_external_access": "false",
                "autoinstall_known_extensions": "false",
                "autoload_known_extensions": "false",
                "memory_limit": "1GB",
                "threads": "2",
                "lock_configuration": "true",
            },
        )

    def consultar(self, sql: str, limite: int = LIMITE_LINHAS) -> Resultado:
        """Valida e executa. Levanta `SQLRecusado` ou `ConsultaFalhou`."""
        cursor = self._con.cursor()
        sql = sql.strip().rstrip(";")
        seguranca.validar(sql, cursor, self.base)
        relogio = threading.Timer(self.limite_segundos, cursor.interrupt)
        inicio = time.perf_counter()
        relogio.start()
        try:
            cursor.execute(sql)
            colunas = [c[0] for c in cursor.description]
            linhas = [_sem_decimal(linha) for linha in cursor.fetchmany(limite + 1)]
        except duckdb.InterruptException as erro:
            raise ConsultaFalhou(
                f"Consulta interrompida depois de {self.limite_segundos:.0f} s."
            ) from erro
        except duckdb.Error as erro:
            raise ConsultaFalhou(str(erro).split("\n\nLINE")[0][:500]) from erro
        finally:
            relogio.cancel()
            cursor.close()
        return Resultado(
            colunas,
            linhas[:limite],
            len(linhas) > limite,
            time.perf_counter() - inicio,
            filtros.que_nao_casam(sql, self.base, self._con.cursor()),
        )

    def colunas(self) -> list[tuple[str, str]]:
        """Tabelas e colunas que existem no arquivo. Uso interno, fora do alcance do modelo."""
        cursor = self._con.cursor()
        return cursor.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'main' AND table_catalog = current_database()"
        ).fetchall()

    def fechar(self) -> None:
        self._con.close()
