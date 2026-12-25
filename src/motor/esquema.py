"""Descrição das tabelas e busca de valores, para o modelo não adivinhar como algo é escrito."""

from __future__ import annotations

import unicodedata

from motor.banco import Banco
from motor.base import Base


def descrever(base: Base, tabela: str | None = None) -> str:
    """Tabelas e colunas com explicação."""
    if tabela and tabela not in base.esquema:
        return f"Tabela '{tabela}' não existe. Existem: {', '.join(base.esquema)}."
    blocos = []
    for nome, colunas in base.esquema.items():
        if tabela in (None, nome):
            corpo = [f"  {c}: {d}" for c, d in colunas.items() if not c.startswith("_")]
            blocos.append("\n".join([f"{nome}: {colunas['_tabela']}", *corpo]))
    return "\n".join(blocos)


def valores(banco: Banco, tabela: str, coluna: str, contem: str = "") -> str:
    """Valores de uma coluna de dimensão ou de categoria. Procura sem ligar para acento."""
    base = banco.base
    if coluna not in base.colunas(tabela):
        return f"Coluna '{tabela}.{coluna}' não existe."
    if coluna in base.esquema[tabela].get("_sem_lista", ()):
        return f"{coluna} é medida, data ou código. Use rodar_sql."
    onde = ""
    if contem:
        alvo = unicodedata.normalize("NFKD", contem).encode("ascii", "ignore").decode()
        alvo = alvo.lower().replace("'", "''")
        onde = f" WHERE lower(strip_accents(CAST({coluna} AS VARCHAR))) LIKE '%{alvo}%'"
    campos = ", ".join([coluna, *base.esquema[tabela].get("_acompanha", {}).get(coluna, [])])
    resultado = banco.consultar(
        f"SELECT {campos}, COUNT(*) AS linhas FROM {tabela}{onde} GROUP BY {campos} "
        f"ORDER BY {campos}",
        limite=30,
    )
    return resultado.como_texto(30)
