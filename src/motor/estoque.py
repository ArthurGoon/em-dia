"""Acha no SQL a soma de um saldo por mais de um mês.

Um saldo é estoque: o saldo de dezembro já contém quase tudo o que havia em
novembro. Somar os doze meses de um ano multiplica o mesmo dinheiro por doze. O resultado
parece um número normal, por isso a conferência olha a árvore da consulta, e não o valor.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

import duckdb


def soma_varios_meses(sql: str, saldos: set[str], mes: set[str], partes: set[str]) -> bool:
    """Verdadeiro se algum SELECT soma um saldo sem separar nem fixar o mês.

    saldos: colunas de estoque. mes: colunas que identificam um mês sozinhas, como ano_mes.
    partes: colunas que só identificam o mês juntas, como ano e mes.
    """
    with duckdb.connect() as con:
        texto = con.execute("SELECT json_serialize_sql(?)", [sql.strip().rstrip(";")]).fetchone()
    arvore = json.loads(texto[0])
    if arvore.get("error"):
        return False
    return _Leitor(saldos, mes, partes).erra(arvore["statements"][0]["node"], {})


class _Leitor:
    def __init__(self, saldos: set[str], mes: set[str], partes: set[str]):
        self.saldos, self.mes, self.partes = saldos, mes, partes

    def erra(self, no: dict, ctes: dict[str, bool]) -> bool:
        """`ctes` diz, para cada WITH visível, se ele já traz um mês só."""
        ctes = dict(ctes)
        for item in no.get("cte_map", {}).get("map", []):
            corpo = item["value"]["query_node"]
            if self.erra(corpo, ctes):
                return True
            ctes[item["key"].lower()] = self.um_mes(corpo, ctes)
        if no["type"] != "SELECT_NODE":
            filhos = no.get("children") or [no.get("left"), no.get("right")]
            return any(self.erra(f, ctes) for f in filhos if f)
        if any(self.erra(sub["subquery"]["node"], ctes) for sub in _internas(no)):
            return True
        if self.um_mes(no, ctes) or self._separa_por_mes(no):
            return False
        expressoes = [no["select_list"], no.get("having"), no.get("modifiers")]
        return any(
            self._colunas(soma) & self.saldos and not self._fixa(soma)
            for soma in _nos(expressoes, entra=False)
            if soma.get("class") == "FUNCTION" and soma["function_name"].lower() == "sum"
        )

    def um_mes(self, no: dict, ctes: dict[str, bool]) -> bool:
        """O resultado deste SELECT vem de um mês só?"""
        if no["type"] != "SELECT_NODE":
            return False
        return self._fixa(no.get("where_clause")) or self._origem_fixa(no["from_table"], ctes)

    def _origem_fixa(self, origem: dict, ctes: dict[str, bool]) -> bool:
        if origem["type"] == "BASE_TABLE":
            return ctes.get(origem["table_name"].lower(), False)
        if origem["type"] == "SUBQUERY":
            return self.um_mes(origem["subquery"]["node"], ctes)
        if origem["type"] == "JOIN":
            if self._fixa(origem.get("condition")):
                return True
            usa = {c.lower() for c in origem.get("using_columns", [])} & self.mes
            lados = [origem["left"], origem["right"]]
            if usa and any(lado["type"] == "SUBQUERY" or self._e_cte(lado, ctes) for lado in lados):
                return True
            return any(self._origem_fixa(lado, ctes) for lado in lados)
        return False

    @staticmethod
    def _e_cte(origem: dict, ctes: dict[str, bool]) -> bool:
        return origem["type"] == "BASE_TABLE" and origem["table_name"].lower() in ctes

    def _separa_por_mes(self, no: dict) -> bool:
        grupos: set[str] = set()
        for grupo in no.get("group_expressions", []):
            grupos |= self._mes_da_expressao(self._resolver(grupo, no["select_list"]))
        return self._basta(grupos)

    @staticmethod
    def _resolver(grupo: dict, lista: list[dict]) -> dict:
        """GROUP BY 1 e GROUP BY apelido apontam para um item do SELECT."""
        if grupo.get("class") == "CONSTANT":
            valor = grupo.get("literal") or grupo.get("value") or {}
            posicao = str(valor.get("text", valor.get("value", "")))
            if posicao.isdigit() and 0 < int(posicao) <= len(lista):
                return lista[int(posicao) - 1]
        if grupo.get("class") == "COLUMN_REF" and len(grupo["column_names"]) == 1:
            nome = grupo["column_names"][0].lower()
            return next((i for i in lista if (i.get("alias") or "").lower() == nome), grupo)
        return grupo

    def _fixa(self, condicao: object) -> bool:
        """A condição deixa passar um mês só (ou o mês escolhido por outra consulta)?"""
        presas: set[str] = set()
        for no in _nos(condicao, entra=False):
            if no.get("type") == "CONJUNCTION_OR":
                return False
            if no.get("type") == "COMPARE_EQUAL" and no.get("class") == "COMPARISON":
                for um, outro in ((no["left"], no["right"]), (no["right"], no["left"])):
                    if not self._mes_da_expressao(outro):
                        presas |= self._mes_da_expressao(um)
            elif no.get("type") == "COMPARE_IN" and len(no["children"]) == 2:
                presas |= self._mes_da_expressao(no["children"][0])
            elif no.get("class") == "SUBQUERY" and no.get("subquery_type") == "ANY":
                presas |= self._mes_da_expressao(no.get("child"))
        return self._basta(presas)

    def _basta(self, colunas: set[str]) -> bool:
        return bool(colunas & self.mes) or (bool(self.partes) and self.partes <= colunas)

    def _mes_da_expressao(self, no: object) -> set[str]:
        """Colunas de mês em estado puro. year(data) não conta: ele junta doze meses."""
        if not isinstance(no, dict):
            return set()
        if no.get("class") == "COLUMN_REF":
            return {no["column_names"][-1].lower()} & (self.mes | self.partes)
        if no.get("class") == "CAST":
            return self._mes_da_expressao(no.get("child"))
        if no.get("class") == "FUNCTION":
            nome = no["function_name"].lower()
            textos = json.dumps(no, ensure_ascii=False).lower()
            por_mes = nome in ("date_trunc", "datetrunc") and '"month"' in textos
            por_mes |= nome == "strftime" and "%m" in textos and "%y" in textos
            if por_mes or nome == "last_day":
                return self._colunas(no) & self.mes
        return set()

    @staticmethod
    def _colunas(no: object) -> set[str]:
        return {
            n["column_names"][-1].lower()
            for n in _nos(no, entra=False)
            if n.get("class") == "COLUMN_REF"
        }


def _internas(no: dict) -> Iterator[dict]:
    """Consultas dentro deste SELECT, no FROM ou em expressão, um nível abaixo."""
    for campo, valor in no.items():
        if campo != "cte_map":
            yield from (n for n in _nos(valor, entra=False) if n.get("subquery"))


def _nos(valor: object, entra: bool = True) -> Iterator[dict]:
    """Objetos da árvore. Com entra=False, mostra a subconsulta mas não o que há dentro dela."""
    if isinstance(valor, dict):
        yield valor
        for campo, filho in valor.items():
            if entra or campo != "subquery":
                yield from _nos(filho, entra)
    elif isinstance(valor, list):
        for filho in valor:
            yield from _nos(filho, entra)
