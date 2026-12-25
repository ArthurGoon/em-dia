"""Lê a pasta que descreve uma base. Trocar de base é trocar essa pasta, e não o código.

base.toml       nome, assunto, período, tabelas fato e arquivos de origem
esquema.toml    dicionário de dados: toda tabela e toda coluna, com explicação
metricas.toml   métricas, regra de comparação e alertas da conferência
dimensoes.toml  como as tabelas se ligam e por onde se pode cortar
sql/*.sql       pipeline, em ordem alfabética
perguntas.toml  perguntas da avaliação (lido só por `avaliacao/`)
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from motor.config import PASTA_BASE
from motor.estoque import soma_varios_meses
from motor.quebras import atravessa


class BaseMalDescrita(ValueError):
    """A configuração está incompleta ou se contradiz. A mensagem diz o arquivo e o campo."""


@dataclass(frozen=True)
class Fato:
    data: str  # coluna que diz quando aconteceu


@dataclass(frozen=True)
class Origem:
    nome: str  # nome com que o SQL do pipeline enxerga os arquivos
    arquivos: str  # padrão, como "vendas_*.csv" ou "vendas_*.zip"
    opcoes: str = ""  # opções do leitor do DuckDB, como "delim = ';'"


@dataclass(frozen=True)
class Metrica:
    chave: str
    nome: str
    unidade: str
    descricao: str
    expressao: str  # o cálculo, em SQL; a tabela fato se chama f
    fato: str
    preenchida: str = ""  # quando o registro tem a informação exigida; vazio é sempre
    exige_minimo: bool = False  # taxa, média ou mediana: grupo pequeno não entra
    estoque: bool = False  # saldo: não se soma entre datas, vale a última de cada período


@dataclass(frozen=True)
class Juncao:
    tabela: str
    chave: str  # coluna da dimensão
    fato: str = ""  # coluna do fato; vazio é a coluna de data


@dataclass(frozen=True)
class Dimensao:
    coluna: str  # "f.canal" está no fato; "l.uf" vem da junção l
    ordem: str = ""  # coluna que põe os grupos na ordem natural
    acompanha: str = ""  # dimensão que desfaz nome repetido, como a UF de uma cidade

    @property
    def junta(self) -> str:
        apelido = self.coluna.split(".")[0]
        return "" if apelido == "f" else apelido


@dataclass(frozen=True)
class Regra:
    """Tamanho mínimo de um grupo para entrar em comparação de taxa."""

    casos_minimos: float
    preenchimento_minimo: float = 0.0
    casos: str = "COUNT(*)"  # como medir o tamanho do grupo
    unidade: str = "casos"


@dataclass(frozen=True)
class Alerta:
    """Erro típico desta base, que dá para ver no SQL.

    Há três tipos. `contem` e `sem` são expressões regulares procuradas no texto. `saldos` são
    colunas de estoque: o alerta vale quando a consulta as soma por mais de um mês. `quebras` são
    os meses em que os clientes trocaram de categoria em `coluna`: o alerta vale quando as
    consultas da resposta olham para os dois lados de uma quebra.
    """

    texto: str
    contem: tuple[str, ...] = ()
    sem: tuple[str, ...] = ()
    saldos: tuple[str, ...] = ()
    mes: tuple[str, ...] = ()  # colunas que identificam um mês sozinhas
    partes_do_mes: tuple[str, ...] = ()  # colunas que só identificam o mês juntas
    coluna: str = ""
    quebras: tuple[str, ...] = ()  # AAAA-MM, o primeiro mês depois da mudança

    def vale_para(self, sql: str, consultas: list[tuple[str, dict]] | None = None) -> bool:
        """`consultas` traz todas as que sustentam a resposta, com o resultado de cada uma."""
        if self.quebras:
            return atravessa(consultas or [], self.coluna, self.quebras)
        if self.saldos:
            return soma_varios_meses(sql, set(self.saldos), set(self.mes), set(self.partes_do_mes))

        def tem(padrao: str) -> bool:
            return bool(re.search(padrao, sql, re.IGNORECASE | re.DOTALL))

        return all(map(tem, self.contem)) and not any(map(tem, self.sem))


@dataclass(frozen=True)
class Base:
    pasta: Path
    arquivo: Path
    nome: str
    descricao: str
    assunto: str
    periodo: str
    fatos: dict[str, Fato]
    esquema: dict[str, dict]
    metricas: dict[str, Metrica]
    regra: Regra
    juncoes: dict[str, Juncao]
    dimensoes: dict[str, Dimensao]
    instrucoes: tuple[str, ...] = ()
    ausentes: tuple = ()
    alertas: tuple[Alerta, ...] = ()
    origens: tuple[Origem, ...] = field(default=())

    def colunas(self, tabela: str) -> set[str]:
        return {c for c in self.esquema.get(tabela, {}) if not c.startswith("_")}

    def serve(self, dimensao: str, fato: str) -> bool:
        """A dimensão existe para esta tabela fato?"""
        dim = self.dimensoes[dimensao]
        if not dim.junta:
            return dim.coluna.split(".")[1] in self.colunas(fato)
        return (self.juncoes[dim.junta].fato or self.fatos[fato].data) in self.colunas(fato)

    def calendario(self, fato: str) -> str | None:
        """Apelido da junção que liga o fato ao calendário."""
        data = self.fatos[fato].data
        return next((a for a, j in self.juncoes.items() if j.fato in ("", data)), None)

    def do_tempo(self, dimensao: str, fato: str) -> bool:
        """A dimensão vem do calendário?"""
        dim = self.dimensoes[dimensao]
        return bool(dim.junta) and dim.junta == self.calendario(fato)

    def sem_informacao(self, valor: object) -> bool:
        """Compara também o tipo, para que o zero de um código não vire falso."""
        return any(type(valor) is type(a) and valor == a for a in self.ausentes)


def carregar(pasta: Path | str = PASTA_BASE) -> Base:
    pasta = Path(pasta)
    geral = _ler(pasta, "base.toml")
    metricas = _ler(pasta, "metricas.toml")
    cortes = _ler(pasta, "dimensoes.toml")
    try:
        fatos = {nome: Fato(**campos) for nome, campos in geral["fatos"].items()}
        padrao = next(iter(fatos))
        base = Base(
            pasta=pasta,
            arquivo=Path(os.environ.get("MOTOR_ARQUIVO") or pasta / geral["arquivo"]),
            nome=geral["nome"],
            descricao=geral["descricao"],
            assunto=geral["assunto"],
            periodo=geral["periodo"],
            instrucoes=tuple(geral.get("instrucoes", ())),
            ausentes=tuple(geral.get("ausentes", ())),
            origens=tuple(Origem(**o) for o in geral.get("origem", ())),
            fatos=fatos,
            esquema=_ler(pasta, "esquema.toml"),
            regra=Regra(**metricas["regra"]),
            alertas=tuple(
                Alerta(**{c: tuple(v) if isinstance(v, list) else v for c, v in a.items()})
                for a in metricas.get("alerta", ())
            ),
            metricas={
                chave: Metrica(**({"chave": chave, "fato": padrao} | campos))
                for chave, campos in metricas["metricas"].items()
            },
            juncoes={a: Juncao(**campos) for a, campos in cortes.get("juncoes", {}).items()},
            dimensoes={n: Dimensao(**campos) for n, campos in cortes["dimensoes"].items()},
        )
    except (KeyError, TypeError, StopIteration) as erro:
        raise BaseMalDescrita(f"Campo faltando ou desconhecido em {pasta}: {erro}") from erro
    problemas = _contradicoes(base)
    if problemas:
        raise BaseMalDescrita("; ".join(problemas))
    return base


def _ler(pasta: Path, nome: str) -> dict:
    caminho = pasta / nome
    if not caminho.exists():
        raise BaseMalDescrita(f"Falta o arquivo {caminho}")
    try:
        return tomllib.loads(caminho.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as erro:
        raise BaseMalDescrita(f"{caminho}: {erro}") from erro


def _contradicoes(base: Base) -> list[str]:
    """O que dá para conferir sem abrir o banco. O resto está em `conferencia.py`."""
    erros = [
        f"esquema.toml: a tabela {tabela} não tem _tabela"
        for tabela, colunas in base.esquema.items()
        if "_tabela" not in colunas
    ]
    for nome, fato in base.fatos.items():
        if fato.data not in base.colunas(nome):
            erros.append(f"base.toml: {nome}.{fato.data} não está em esquema.toml")
    for m in base.metricas.values():
        if m.fato not in base.fatos:
            erros.append(f"metricas.toml: {m.chave} usa o fato desconhecido {m.fato}")
        elif m.estoque and base.calendario(m.fato) is None:
            erros.append(f"metricas.toml: {m.chave} é estoque e não há calendário para {m.fato}")
    for apelido, j in base.juncoes.items():
        if apelido == "f":
            erros.append("dimensoes.toml: o apelido f é reservado para o fato")
        if j.chave not in base.colunas(j.tabela):
            erros.append(f"dimensoes.toml: {j.tabela}.{j.chave} não está em esquema.toml")
    for nome, dim in base.dimensoes.items():
        erros += _contradicoes_da_dimensao(base, nome, dim)
    return erros


def _contradicoes_da_dimensao(base: Base, nome: str, dim: Dimensao) -> list[str]:
    if dim.junta and dim.junta not in base.juncoes:
        return [f"dimensoes.toml: {nome} usa a junção desconhecida {dim.junta}"]
    if dim.acompanha and dim.acompanha not in base.dimensoes:
        return [f"dimensoes.toml: {nome} acompanha {dim.acompanha}, que não existe"]
    if dim.acompanha and (not dim.junta or base.dimensoes[dim.acompanha].junta != dim.junta):
        return [f"dimensoes.toml: {nome} e {dim.acompanha} precisam vir da mesma junção"]
    if not any(base.serve(nome, fato) for fato in base.fatos):
        return [f"dimensoes.toml: {nome} não se liga a nenhum fato"]
    if dim.junta:
        coluna = dim.coluna.split(".")[1]
        if coluna not in base.colunas(base.juncoes[dim.junta].tabela):
            return [f"dimensoes.toml: {dim.coluna} não está em esquema.toml"]
    return []
