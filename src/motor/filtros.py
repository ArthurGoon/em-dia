"""Avisa quando um filtro de texto não casa com nenhum valor da base.

`lower(modalidade) LIKE '%rural%'` não encontra 'Financiamentos rurais' e não dá erro: a consulta
roda, devolve nulo, zero ou só a outra metade da comparação, e parece uma resposta.

O filtro é tirado inteiro da árvore da consulta, com as funções que estiverem em volta da coluna,
e rodado contra os valores distintos dela. Se nenhum passa, o aviso volta para o modelo junto com
o resultado.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator

import duckdb

from motor.base import Base

POSITIVO = {"!~~": "~~", "!~~*": "~~*"}  # NOT LIKE e NOT ILIKE
BUSCAS = {"~~", "~~*", "~~~", "contains", "starts_with", "ends_with", "prefix", "suffix"}
BUSCAS |= {"regexp_matches", "regexp_full_match", *POSITIVO}


def que_nao_casam(sql: str, base: Base, con: duckdb.DuckDBPyConnection) -> list[str]:
    arvore = _ler(sql, con)
    trocadas = _refeitas(arvore)
    avisos = []
    for filtro in _filtros(arvore):
        colunas = {c["column_names"][-1].lower() for c in _nos(filtro, "COLUMN_REF")}
        if len(colunas) != 1 or colunas & trocadas or next(_nos(filtro, "SUBQUERY"), None):
            continue
        coluna = colunas.pop()
        if _alguem_passa(filtro, coluna, base, con) is False:
            textos = " ou ".join(f"'{t}'" for t in dict.fromkeys(_textos(filtro)))
            avisos.append(
                f"AVISO: nenhum valor de {coluna} casa com {textos}, então esse filtro não pega "
                "nada. Veja como os valores estão escritos com ver_esquema."
            )
    return list(dict.fromkeys(avisos))


def _ler(sql: str, con: duckdb.DuckDBPyConnection) -> dict:
    return json.loads(con.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0])


def _nos(no: object, classe: str) -> Iterator[dict]:
    if isinstance(no, dict):
        if no.get("class") == classe:
            yield no
        no = list(no.values())
    if isinstance(no, list):
        for item in no:
            yield from _nos(item, classe)


def _textos(no: dict) -> list[str]:
    literais = [c.get("literal", {}) for c in _nos(no, "CONSTANT")]
    return [x["text"] for x in literais if x.get("kind") == "STRING"]


def _refeitas(no: object) -> set[str]:
    """Nomes que a consulta deu a uma conta própria: `CASE ... AS porte` não é mais o porte."""
    if isinstance(no, list):
        return set().union(*map(_refeitas, no))
    if not isinstance(no, dict):
        return set()
    nomes = set().union(*map(_refeitas, no.values()))
    for item in no.get("select_list") or []:
        if item.get("alias") and item.get("class") != "COLUMN_REF":
            nomes.add(item["alias"].lower())
    return nomes


def _filtros(no: object) -> Iterator[dict]:
    """Cada filtro de texto, já na forma afirmativa. De um IN sai um filtro por item."""
    if isinstance(no, list):
        for item in no:
            yield from _filtros(item)
        return
    if not isinstance(no, dict):
        return
    classe, tipo = no.get("class"), no.get("type")
    if tipo == "CONJUNCTION_OR":
        partes = [f for filho in no["children"] for f in _filtros(filho)]
        colunas = {c["column_names"][-1].lower() for p in partes for c in _nos(p, "COLUMN_REF")}
        if len(partes) == len(no["children"]) and len(colunas) == 1:
            yield {**no, "children": partes}  # basta uma das alternativas casar
        else:
            yield from partes
        return
    achado = None
    if classe == "COMPARISON" and tipo in ("COMPARE_EQUAL", "COMPARE_NOTEQUAL"):
        achado = {**no, "type": "COMPARE_EQUAL"}
    elif tipo in ("COMPARE_IN", "COMPARE_NOT_IN"):
        for item in no["children"][1:]:
            um = {**no, "type": "COMPARE_IN", "children": [no["children"][0], item]}
            if _textos(um) and next(_nos(um, "COLUMN_REF"), None):
                yield um
        return
    elif classe == "FUNCTION" and no["function_name"].lower() in BUSCAS:
        nome = no["function_name"].lower()
        nome = POSITIVO.get(nome, nome)
        achado = {**no, "function_name": nome, "qualified_name": {"path": [nome]}}
    if achado:
        if _textos(achado) and next(_nos(achado, "COLUMN_REF"), None):
            yield achado
        return
    for valor in no.values():
        yield from _filtros(valor)


def _alguem_passa(
    filtro: dict, coluna: str, base: Base, con: duckdb.DuckDBPyConnection
) -> bool | None:
    """Nulo quando a coluna não é um texto da base: apelido, data ou número."""
    filtro = copy.deepcopy(filtro)
    for c in _nos(filtro, "COLUMN_REF"):
        c["column_names"] = [coluna]
    achou_coluna = False
    for tabela in base.esquema:
        if coluna not in base.colunas(tabela):
            continue
        try:
            tipo = con.execute(f"SELECT typeof({coluna}) FROM {tabela} LIMIT 1").fetchone()
            if not tipo or tipo[0] != "VARCHAR":
                continue
            molde = _ler(
                f"SELECT 1 FROM (SELECT DISTINCT {coluna} FROM {tabela}) WHERE TRUE LIMIT 1", con
            )
            molde["statements"][0]["node"]["where_clause"] = filtro
            sql = con.execute("SELECT json_deserialize_sql(?)", [json.dumps(molde)]).fetchone()[0]
            if con.execute(sql).fetchone():
                return True
        except duckdb.Error:
            return None  # na dúvida, sem aviso
        achou_coluna = True
    return False if achou_coluna else None
