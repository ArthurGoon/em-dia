"""Mudança de cadastro: quando comparar a mesma categoria em duas datas engana.

O total não muda, mas clientes trocam de categoria de um mês para o outro. A mesma palavra passa
a descrever outro grupo, e a diferença entre as datas vira mistura de duas coisas.
"""

from __future__ import annotations

import re

MES = re.compile(r"\b(20\d\d)-(0[1-9]|1[0-2])(?!\d)")
ANO = re.compile(r"(?<![\d-])(20\d\d)(?![\d-])")


def atravessa(consultas: list[tuple[str, dict]], coluna: str, quebras: tuple[str, ...]) -> bool:
    """As consultas que usam a coluna olham para os dois lados de alguma quebra?

    Cada consulta é (sql, tabela do resultado). As datas do resultado valem mais que as do SQL,
    porque um período pedido pode ter devolvido só a última data. Ano solto conta como dezembro.
    """
    datas: set[str] = set()
    for sql, tabela in consultas:
        if re.search(rf"\b{coluna}\b", sql, re.IGNORECASE):
            datas |= _do_resultado(tabela) or _do_texto(sql)
    return any(min(datas) < quebra <= max(datas) for quebra in quebras) if datas else False


def _do_texto(texto: str) -> set[str]:
    meses = {f"{a}-{m}" for a, m in MES.findall(texto)}
    return meses | {f"{a}-12" for a in ANO.findall(texto)}


def _do_resultado(tabela: dict) -> set[str]:
    textos = [v for linha in tabela["linhas"] for v in linha if isinstance(v, str)]
    return {f"{a}-{m}" for t in textos for a, m in MES.findall(t)}
