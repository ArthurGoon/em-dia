"""Decide se um SQL pode rodar. Nada aqui confia no modelo que escreveu a consulta.

São três barreiras independentes:
1. o banco abre em modo de leitura, sem acesso a arquivo ou rede (ver `banco.py`);
2. este módulo lê a árvore sintática da consulta, e não o texto, e só aceita SELECT em
   tabelas descritas em `esquema.toml` e em funções de uma lista;
3. a consulta roda com limite de linhas e de tempo.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass

import duckdb

from motor.base import Base

AGREGACOES = frozenset(
    """
    any_value arg_max arg_min avg bool_and bool_or corr count count_if count_star countif
    covar_pop first last max max_by mean median min min_by mode product quantile quantile_cont
    quantile_disc percentile_cont percentile_disc regr_intercept regr_r2 regr_slope stddev
    stddev_pop stddev_samp sum var_pop var_samp variance approx_count_distinct approx_quantile
    list array_agg string_agg group_concat listagg grouping
    """.split()
)
# Agregações que juntam valores de volta em uma lista: sobre um fato, devolveriam os registros
JUNTAM = frozenset({"list", "array_agg", "string_agg", "group_concat", "listagg"})
FUNCOES = AGREGACOES | frozenset(
    """
    + - * / // % ^ ** || ~~ !~~ ~~* !~~* ~ abs ceil ceiling floor round trunc sign sqrt ln log
    log10 log2 exp pow power greatest least mod divide year month day quarter week weekofyear
    isodow dayofweek dow dayofyear dayname monthname date_part datepart date_trunc datetrunc
    date_diff datediff date_sub date_add last_day make_date strftime strptime extract to_days
    to_months to_years epoch isoyear lower upper trim ltrim rtrim length len substring substr
    left right replace concat concat_ws contains starts_with ends_with prefix suffix
    like_escape ilike_escape strip_accents lpad rpad split_part regexp_matches regexp_replace
    regexp_extract format printf instr position strpos coalesce ifnull nullif if isnan isinf
    list_value list_contains list_extract array_extract struct_pack struct_extract row
    row_number rank dense_rank percent_rank cume_dist ntile lag lead first_value last_value
    nth_value generate_series range unnest
    """.split()
)
FUNCOES_DE_TABELA = frozenset({"generate_series", "range", "unnest"})
ORIGENS = frozenset(
    {"BASE_TABLE", "JOIN", "SUBQUERY", "EMPTY", "EXPRESSION_LIST", "TABLE_FUNCTION"}
)


class SQLRecusado(ValueError):
    """A consulta não passou pela validação. A mensagem volta para o modelo corrigir."""


UM_A_UM = "A consulta devolveria registros um a um. Use COUNT, SUM, AVG, MEDIAN ou GROUP BY."


def validar(sql: str, con: duckdb.DuckDBPyConnection, base: Base) -> None:
    """Levanta `SQLRecusado` se a consulta não for um único SELECT agregado e permitido."""
    texto = con.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0]
    arvore = json.loads(texto)
    if arvore.get("error"):
        if arvore.get("error_type") == "not implemented":
            raise SQLRecusado("Só consultas SELECT são permitidas.")
        raise SQLRecusado(f"SQL inválido: {arvore.get('error_message', 'erro de sintaxe')}")
    comandos = arvore["statements"]
    if len(comandos) != 1:
        raise SQLRecusado("Envie uma consulta por vez.")

    raiz = comandos[0]["node"]
    apelidos = {
        item["key"].lower()
        for no in _nos(raiz)
        if isinstance(no.get("cte_map"), dict)
        for item in no["cte_map"].get("map", [])
    }
    for no in _nos(raiz):
        _conferir_no(no, apelidos, base)
    colunas = {c for tabela in base.esquema for c in base.colunas(tabela)}
    if _Alcance(colunas).individual(raiz, {t: t in base.fatos for t in base.esquema}):
        raise SQLRecusado(UM_A_UM)


def _nos(valor: object) -> Iterator[dict]:
    """Percorre todos os objetos da árvore."""
    if isinstance(valor, dict):
        yield valor
        for filho in valor.values():
            yield from _nos(filho)
    elif isinstance(valor, list):
        for filho in valor:
            yield from _nos(filho)


def _conferir_no(no: dict, apelidos: set[str], base: Base) -> None:
    tipo = no.get("type")
    if tipo == "BASE_TABLE":
        nome = no["table_name"].lower()
        qualificada = no.get("schema_name") not in ("", "main") or no.get("catalog_name")
        if qualificada or (nome not in base.esquema and nome not in apelidos):
            existem = ", ".join(sorted(base.esquema))
            raise SQLRecusado(f"Tabela não permitida: {no['table_name']}. Use só: {existem}.")
    elif tipo == "TABLE_FUNCTION":
        nome = no["function"].get("function_name", "").lower()
        if nome not in FUNCOES_DE_TABELA:
            raise SQLRecusado(f"Função de tabela não permitida: {nome}.")
    elif tipo in ("SHOW_REF", "PIVOT", "BOUND_TABLE_REF", "DELIM_GET"):
        raise SQLRecusado("Só consultas SELECT são permitidas.")
    if "from_table" in no and no["from_table"]["type"] not in ORIGENS:
        raise SQLRecusado("Origem de dados não permitida.")
    if no.get("class") in ("FUNCTION", "WINDOW"):
        nome = no.get("function_name", "").lower()
        if nome and nome not in FUNCOES:
            raise SQLRecusado(f"Função não permitida: {nome}.")
    if no.get("class") == "COLUMN_REF" and no["column_names"][-1].lower() == "rowid":
        raise SQLRecusado("rowid não pode ser usado: ele identifica o registro.")


@dataclass(frozen=True)
class _Alcance:
    """Descobre se o resultado de uma consulta tem uma linha por registro de um fato.

    `tabelas` diz, para cada nome visível naquele ponto (tabela da base ou WITH), se ele lista
    registros. Uma consulta interna pode listar, desde que a de fora agregue. Todo SELECT é
    visitado, também os de dentro de WHERE, porque nome desconhecido é recusado aqui.
    """

    colunas: set[str]

    def individual(self, no: dict, tabelas: dict[str, bool]) -> bool:
        tabelas = dict(tabelas)
        for item in no.get("cte_map", {}).get("map", []):
            tabelas[item["key"].lower()] = self.individual(item["value"]["query_node"], tabelas)
        if no["type"] == "SET_OPERATION_NODE":
            partes = no.get("children") or [no["left"], no["right"]]
            listam = [self.individual(parte, tabelas) for parte in partes]  # visita todas
            return any(listam)
        if no["type"] == "RECURSIVE_CTE_NODE":
            comeco = self.individual(no["left"], tabelas)
            repete = self.individual(no["right"], tabelas | {no["cte_name"].lower(): comeco})
            return comeco or repete
        if no["type"] != "SELECT_NODE":
            raise SQLRecusado("Forma de consulta não permitida.")
        return self._select(no, tabelas)

    def _select(self, no: dict, tabelas: dict[str, bool]) -> bool:
        origem = self._origem(no["from_table"], tabelas)
        for campo, valor in no.items():
            if campo not in ("cte_map", "from_table", "select_list"):
                self._expressao(valor, tabelas)
        if self._expressao(no["select_list"], tabelas):
            return True
        if not origem:
            return False
        if any(_tem_agregacao(e, JUNTAM) for e in no["select_list"]):
            raise SQLRecusado(UM_A_UM)
        if self._usa_registro_inteiro(no):
            raise SQLRecusado(UM_A_UM)
        return not (no.get("group_expressions") or any(map(_tem_agregacao, no["select_list"])))

    def _origem(self, origem: dict, tabelas: dict[str, bool]) -> bool:
        tipo = origem["type"]
        if tipo == "BASE_TABLE":
            nome = origem["table_name"].lower()
            if nome not in tabelas:
                raise SQLRecusado(f"Tabela não permitida: {origem['table_name']}.")
            return tabelas[nome]
        if tipo == "SUBQUERY":
            return self.individual(origem["subquery"]["node"], tabelas)
        if tipo == "JOIN":
            self._expressao(origem.get("condition"), tabelas)
            listam = [self._origem(origem[lado], tabelas) for lado in ("left", "right")]
            return any(listam)
        return self._expressao(origem, tabelas)  # VALUES e função de tabela

    def _expressao(self, valor: object, tabelas: dict[str, bool]) -> bool:
        """Visita as subconsultas de uma expressão. Verdadeiro se o valor de alguma é registro."""
        achou = False
        for sub in _subconsultas(valor):
            lista = self.individual(sub["subquery"]["node"], tabelas)
            achou |= lista and sub["subquery_type"] == "SCALAR"
        return achou

    def _usa_registro_inteiro(self, no: dict) -> bool:
        """Em DuckDB, o nome da tabela sozinho vale pela linha toda: first(f), max(f)."""
        nomes = set(_nomes_de_tabela(no["from_table"])) - self.colunas
        return any(
            len(n["column_names"]) == 1 and n["column_names"][0].lower() in nomes
            for n in _nos(no["select_list"])
            if n.get("class") == "COLUMN_REF"
        )


def _nomes_de_tabela(origem: dict) -> Iterator[str]:
    if origem["type"] == "JOIN":
        yield from _nomes_de_tabela(origem["left"])
        yield from _nomes_de_tabela(origem["right"])
    else:
        yield (origem.get("alias") or origem.get("table_name") or "").lower()


def _subconsultas(valor: object) -> Iterator[dict]:
    """Subconsultas de uma expressão, sem entrar nelas."""
    if isinstance(valor, dict):
        if valor.get("class") == "SUBQUERY":
            yield valor
            valor = valor.get("child")
        filhos = valor.values() if isinstance(valor, dict) else ()
        for filho in filhos:
            yield from _subconsultas(filho)
    elif isinstance(valor, list):
        for filho in valor:
            yield from _subconsultas(filho)


def _tem_agregacao(expressao: object, quais: frozenset[str] = AGREGACOES) -> bool:
    """Procura agregação na expressão, sem entrar em subconsulta nem em função de janela."""
    if isinstance(expressao, dict):
        if expressao.get("class") in ("SUBQUERY", "WINDOW"):
            return False
        if expressao.get("class") == "FUNCTION" and expressao["function_name"] in quais:
            return True
        return any(_tem_agregacao(v, quais) for v in expressao.values())
    if isinstance(expressao, list):
        return any(_tem_agregacao(v, quais) for v in expressao)
    return False
