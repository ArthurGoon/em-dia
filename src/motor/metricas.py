"""Camada de métricas: transforma um pedido simples em SQL com a definição oficial."""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from motor.banco import Banco, Resultado
from motor.base import Dimensao, Juncao, Metrica
from motor.config import LIMITE_LINHAS

REGRA_DO_ESTOQUE = (
    "ESTOQUE: estas métricas são o saldo de uma data. Nunca some datas diferentes. O valor de um "
    "ano é o da última data do ano, e o de um período é o da última data dele. Compare datas pela "
    "diferença."
)


class PedidoInvalido(ValueError):
    """Métrica, dimensão ou valor que não existe. A mensagem sugere o que existe."""


@dataclass(frozen=True)
class Pedido:
    metrica: str
    agrupar_por: list[str] = field(default_factory=list)
    filtros: dict[str, object] = field(default_factory=dict)
    de: str | None = None  # 'AAAA', 'AAAA-MM' ou 'AAAA-MM-DD'
    ate: str | None = None
    ordem: str = "natural"  # natural, maior ou menor
    limite: int = 50
    minimo: int | None = None


class CamadaMetricas:
    def __init__(self, banco: Banco):
        self.banco = banco
        self.base = banco.base
        self.metricas = self.base.metricas
        self._datas: int | None = None
        self._valores = {nome: self._ler_valores(nome) for nome in self.base.dimensoes}

    # ---------- catálogo ----------

    def definicoes(self) -> str:
        """O que cada métrica significa, em texto."""
        linhas = ["MÉTRICAS"]
        linhas += [f"- {m.chave} ({m.unidade}): {m.descricao}" for m in self.metricas.values()]
        if any(m.estoque for m in self.metricas.values()):
            linhas.append(REGRA_DO_ESTOQUE)
        linhas.append("REGRA DE COMPARAÇÃO: " + self.texto_da_regra())
        return "\n".join(linhas)

    def catalogo(self) -> str:
        """Definições mais as dimensões aceitas por `consultar`."""
        linhas = [self.definicoes()]
        linhas.append("DIMENSÕES (servem para agrupar e filtrar)")
        for nome, valores in self._valores.items():
            if len(valores) <= 14:
                texto = ", ".join(str(v) for v in valores)
            else:
                texto = f"{len(valores)} valores, como {valores[0]}, {valores[1]}"
            outras = self.metricas.values()
            de_fora = [m.chave for m in outras if not self.base.serve(nome, m.fato)]
            ressalva = f" (não vale para {', '.join(de_fora)})" if de_fora else ""
            linhas.append(f"- {nome}: {texto}{ressalva}")
        return "\n".join(linhas)

    def texto_da_regra(self) -> str:
        regra = self.base.regra
        if regra.casos != "COUNT(*)":
            minimo = f"{regra.casos_minimos:,.0f}".replace(",", ".")
            return (
                f"em taxa por grupo, só entra grupo com pelo menos {minimo} {regra.unidade}. "
                "Grupo sem informação não entra."
            )
        return (
            "em taxa, média ou mediana por grupo, só entra grupo com pelo menos "
            f"{regra.casos_minimos} casos na conta e {regra.preenchimento_minimo:.0%} dos "
            "registros preenchidos. Grupo sem informação não entra."
        )

    def _ler_valores(self, nome: str) -> list:
        """Valores que existem em cada dimensão, na ordem natural."""
        dim = self.base.dimensoes[nome]
        if dim.junta:
            tabelas = [f"{self.base.juncoes[dim.junta].tabela} AS {dim.junta}"]
        else:
            tabelas = [f"{fato} AS f" for fato in self.base.fatos if self.base.serve(nome, fato)]
        achados: dict[object, object] = {}
        for tabela in tabelas:
            sql = (
                f"SELECT {dim.coluna}, MIN({dim.ordem or dim.coluna}) AS o FROM {tabela} "
                f"WHERE {dim.coluna} IS NOT NULL GROUP BY 1"
            )
            achados |= dict(self.banco.consultar(sql, limite=20_000).linhas)
        return sorted(achados, key=achados.get)

    # ---------- consulta ----------

    def consultar(self, pedido: Pedido) -> tuple[str, Resultado]:
        sql = self.escrever_sql(pedido)
        return sql, self.banco.consultar(sql)

    def escrever_sql(self, p: Pedido) -> str:
        metrica = self._metrica(p.metrica)
        if p.ordem not in ("natural", "maior", "menor"):
            raise PedidoInvalido("ordem deve ser natural, maior ou menor")
        for nome in [*p.agrupar_por, *p.filtros]:
            self._dimensao(nome, metrica)

        usadas: list[str] = []  # junções, na ordem em que aparecem
        onde = [self._filtro(nome, valor, usadas, p.filtros) for nome, valor in p.filtros.items()]
        data = f"f.{self.base.fatos[metrica.fato].data}"
        if metrica.estoque:
            onde += self._fechamento(data, metrica, p)
        else:
            onde += self._periodo(data, p.de, p.ate)

        campos, grupos, ordem_natural = [], [], []
        for nome in p.agrupar_por:
            dim = self.base.dimensoes[nome]
            _juntar(usadas, dim.junta)
            campos.append(f"{dim.coluna} AS {nome}")
            grupos.append(dim.coluna)
            if dim.acompanha:
                coluna = self.base.dimensoes[dim.acompanha].coluna
                campos.append(f"{coluna} AS {dim.acompanha}_de_{nome}")
                grupos.append(coluna)
            if dim.ordem:
                grupos.append(dim.ordem)
            ordem_natural.append(dim.ordem or dim.coluna)
            if nome not in p.filtros:
                ausentes = [v for v in self._valores[nome] if self.base.sem_informacao(v)]
                onde += [f"{dim.coluna} <> {_literal(v)}" for v in ausentes]

        campos.append(f"{metrica.expressao} AS {metrica.chave}")
        casos = self.base.regra.casos
        if metrica.preenchida:
            casos = f"COUNT(*) FILTER (WHERE {metrica.preenchida})"
            campos.append(f"{casos} AS casos_na_conta")
            campos.append(f"100.0 * {casos} / COUNT(*) AS preenchidos_pct")
        if metrica.estoque and not any(self._e_a_data(n, metrica) for n in p.agrupar_por):
            campos.append(f"MAX({data}) AS data_de_referencia")

        sql = ["SELECT", "    " + ",\n    ".join(campos), f"FROM {metrica.fato} AS f"]
        sql += [self._join(apelido, metrica) for apelido in usadas]
        if onde:
            sql.append("WHERE " + "\n  AND ".join(onde))
        if grupos:
            sql.append("GROUP BY " + ", ".join(dict.fromkeys(grupos)))
            if metrica.exige_minimo:
                regra = self.base.regra
                minimo = regra.casos_minimos if p.minimo is None else int(p.minimo)
                sql.append(f"HAVING {casos} >= {minimo}")
                if metrica.preenchida:
                    sql.append(f"  AND {casos} >= {regra.preenchimento_minimo} * COUNT(*)")
            if p.ordem == "natural":
                sql.append("ORDER BY " + ", ".join(ordem_natural))
            else:
                sentido = "DESC" if p.ordem == "maior" else "ASC"
                sql.append(f"ORDER BY {metrica.chave} {sentido}, " + ", ".join(ordem_natural))
            sql.append(f"LIMIT {max(1, min(int(p.limite), LIMITE_LINHAS))}")
        return "\n".join(sql)

    # ---------- peças ----------

    def _metrica(self, chave: str) -> Metrica:
        if chave not in self.metricas:
            raise PedidoInvalido(
                f"Métrica '{chave}' não existe. Existem: {', '.join(self.metricas)}."
            )
        return self.metricas[chave]

    def _dimensao(self, nome: str, metrica: Metrica) -> Dimensao:
        servem = [n for n in self.base.dimensoes if self.base.serve(n, metrica.fato)]
        if nome not in servem:
            motivo = "não vale para" if nome in self.base.dimensoes else "não existe em"
            raise PedidoInvalido(
                f"Dimensão '{nome}' {motivo} {metrica.chave}. Existem: {', '.join(servem)}."
            )
        return self.base.dimensoes[nome]

    def _join(self, apelido: str, metrica: Metrica) -> str:
        j: Juncao = self.base.juncoes[apelido]
        coluna = j.fato or self.base.fatos[metrica.fato].data
        return f"JOIN {j.tabela} AS {apelido} ON {apelido}.{j.chave} = f.{coluna}"

    def _filtro(self, nome: str, valor: object, usadas: list[str], todos: dict) -> str:
        dim = self.base.dimensoes[nome]
        _juntar(usadas, dim.junta)
        valores = valor if isinstance(valor, list) else [valor]
        if not valores:
            raise PedidoInvalido(f"Filtro '{nome}' está vazio.")
        achados = [self._valor_existente(nome, v) for v in valores]
        if dim.acompanha and dim.acompanha not in todos:
            self._exigir_acompanhante(dim, achados)
        if len(achados) == 1:
            return f"{dim.coluna} = {_literal(achados[0])}"
        return f"{dim.coluna} IN ({', '.join(_literal(v) for v in achados)})"

    def _valor_existente(self, nome: str, valor: object) -> object:
        """Aceita 'sao paulo' ou 'São Paulo' e devolve o valor como está na base."""
        mapa = {_simples(v): v for v in self._valores[nome]}
        chave = _simples(valor)
        if chave in mapa:
            return mapa[chave]
        perto = difflib.get_close_matches(chave, mapa, n=4, cutoff=0.6)
        dica = ", ".join(str(mapa[k]) for k in perto) or ", ".join(
            str(v) for v in self._valores[nome][:12]
        )
        raise PedidoInvalido(f"'{valor}' não existe em {nome}. Parecidos: {dica}.")

    def _exigir_acompanhante(self, dim: Dimensao, valores: list) -> None:
        """Nome que se repete (a mesma cidade em dois estados) só vale com o acompanhante."""
        tabela = self.base.juncoes[dim.junta].tabela
        outra = self.base.dimensoes[dim.acompanha].coluna
        repetidos = self.banco.consultar(
            f"SELECT {dim.coluna}, STRING_AGG(DISTINCT CAST({outra} AS VARCHAR), ', ' "
            f"ORDER BY CAST({outra} AS VARCHAR)) FROM {tabela} AS {dim.junta} "
            f"WHERE {dim.coluna} IN ({', '.join(_literal(v) for v in valores)}) "
            f"GROUP BY 1 HAVING COUNT(DISTINCT {outra}) > 1"
        ).linhas
        if repetidos:
            texto = "; ".join(f"{nome} existe em {onde}" for nome, onde in repetidos)
            raise PedidoInvalido(f"{texto}. Filtre também por {dim.acompanha}.")

    def _fechamento(self, data: str, metrica: Metrica, p: Pedido) -> list[str]:
        """Saldo não se soma entre datas: fica só a última data de cada período pedido."""
        fato = metrica.fato
        grupos = [n for n in p.agrupar_por if self.base.do_tempo(n, fato)]
        if any(self._e_a_data(n, metrica) for n in grupos):
            return self._periodo(data, p.de, p.ate)  # cada grupo já é uma data
        t = self.base.calendario(fato)
        juncao = self.base.juncoes[t]
        filtros = {n: v for n, v in p.filtros.items() if self.base.do_tempo(n, fato)}
        onde = [self._filtro(n, v, [], p.filtros) for n, v in filtros.items()]
        onde += self._periodo(f"{t}.{juncao.chave}", p.de, p.ate)
        sql = f"SELECT MAX({t}.{juncao.chave}) FROM {juncao.tabela} AS {t}"
        if onde:
            sql += " WHERE " + " AND ".join(onde)
        if grupos:
            sql += " GROUP BY " + ", ".join(self.base.dimensoes[n].coluna for n in grupos)
        return [f"{data} {'IN' if grupos else '='} ({sql})"]

    def _e_a_data(self, nome: str, metrica: Metrica) -> bool:
        """A dimensão tem um valor para cada data do calendário, como ano_mes em base mensal?"""
        if not self.base.do_tempo(nome, metrica.fato):
            return False
        if self._datas is None:
            tabela = self.base.juncoes[self.base.calendario(metrica.fato)].tabela
            self._datas = self.banco.consultar(f"SELECT COUNT(*) FROM {tabela}").linhas[0][0]
        return len(self._valores[nome]) == self._datas

    @staticmethod
    def _periodo(coluna: str, de: str | None, ate: str | None) -> list[str]:
        partes = []
        if de:
            partes.append(f"{coluna} >= DATE '{_primeiro_dia(de)}'")
        if ate:  # menor que o dia seguinte: funciona também quando a coluna tem hora
            partes.append(f"{coluna} < DATE '{_dia_seguinte(ate)}'")
        return partes


def _juntar(usadas: list[str], apelido: str) -> None:
    if apelido and apelido not in usadas:
        usadas.append(apelido)


def _literal(valor: object) -> str:
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return "'" + str(valor).replace("'", "''") + "'"
    return str(valor)


def _simples(valor: object) -> str:
    sem_acento = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def _primeiro_dia(texto: str) -> date:
    """'2021' vira 2021-01-01; '2021-02' vira 2021-02-01."""
    ano, mes, dia = _partes(texto)
    return _data(texto, ano, mes or 1, dia or 1)


def _dia_seguinte(texto: str) -> date:
    """O dia depois do fim: '2021' vira 2022-01-01; '2021-02' vira 2021-03-01."""
    ano, mes, dia = _partes(texto)
    if dia:
        return _data(texto, ano, mes, dia) + timedelta(days=1)
    _data(texto, ano, mes or 12, 1)
    return _data(texto, ano + 1, 1, 1) if mes in (None, 12) else date(ano, mes + 1, 1)


def _partes(texto: str) -> tuple[int, int | None, int | None]:
    achado = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", str(texto).strip())
    if not achado:
        raise PedidoInvalido(f"Data '{texto}' deve ser AAAA, AAAA-MM ou AAAA-MM-DD.")
    ano, mes, dia = (int(p) if p else None for p in achado.groups())
    return ano, mes, dia


def _data(texto: str, ano: int, mes: int, dia: int) -> date:
    try:
        return date(ano, mes, dia)
    except ValueError as erro:
        raise PedidoInvalido(f"Data '{texto}' não existe.") from erro
