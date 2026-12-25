"""Dos arquivos brutos à base DuckDB.

O trabalho está em `sql/`, na pasta da base, em ordem alfabética. Este módulo só executa,
confere as regras de qualidade e publica: se alguma regra falha, a base anterior continua.

O que os arquivos SQL precisam deixar pronto:
- as tabelas descritas em `esquema.toml`, no esquema principal;
- `qualidade.testes (regra, falhas)`: uma linha por regra, e falhas tem que ser zero;
- `qualidade.descarte (situacao, registros)`: quantos entraram e quantos saíram, e por quê.
Tabela de passagem fica em `etapa.` e não vai para a base publicada.
"""

from __future__ import annotations

import argparse
import os
import shutil
import time
import zipfile
from pathlib import Path

import duckdb

from motor.base import Base, Origem, carregar

LEITORES = {".parquet": "read_parquet", ".csv": "read_csv", ".gz": "read_csv"}


class QualidadeReprovada(RuntimeError):
    """Alguma regra de `qualidade.testes` encontrou linhas erradas."""


def construir(base: Base, pasta_bruta: Path, memoria: str = "2GB") -> dict[str, int]:
    """Constrói em um arquivo temporário e só troca a base oficial se tudo passar."""
    achados = {o.nome: _arquivos(Path(pasta_bruta), o) for o in base.origens}
    etapas = sorted((base.pasta / "sql").glob("*.sql"))
    if not etapas:
        raise FileNotFoundError(f"Nenhum arquivo SQL em {base.pasta / 'sql'}")
    destino = base.arquivo
    destino.parent.mkdir(parents=True, exist_ok=True)
    rascunho = destino.with_suffix(".rascunho.duckdb")
    preparo = destino.with_suffix(".preparo.duckdb")
    abertos = destino.with_suffix(".abertos")  # Parquet tirados dos zips
    for caminho in (rascunho, preparo):
        caminho.unlink(missing_ok=True)

    shutil.rmtree(abertos, ignore_errors=True)
    con = duckdb.connect(str(rascunho))
    try:
        con.execute(f"SET memory_limit = '{memoria}'")
        con.execute("SET threads = 2")
        # As tabelas de passagem ficam em outro arquivo, apagado no fim
        con.execute(f"ATTACH {_texto(preparo)} AS preparo")
        con.execute("CREATE SCHEMA preparo.etapa")
        con.execute("CREATE SCHEMA qualidade")
        for origem in base.origens:
            leitura = _leitura(con, origem, achados[origem.nome], abertos)
            con.execute(f"CREATE TEMP VIEW {origem.nome} AS SELECT * FROM {leitura}")
        for etapa in etapas:
            inicio = time.perf_counter()
            con.execute(etapa.read_text(encoding="utf-8").replace("etapa.", "preparo.etapa."))
            print(f"{etapa.stem:<24} {time.perf_counter() - inicio:6.1f} s")
        conferir(con)
        resumo = dict(con.execute("SELECT situacao, registros FROM qualidade.descarte").fetchall())
        con.execute("DETACH preparo")
    except BaseException:
        con.close()
        rascunho.unlink(missing_ok=True)
        raise
    finally:
        con.close()
        preparo.unlink(missing_ok=True)
        shutil.rmtree(abertos, ignore_errors=True)
    os.replace(rascunho, destino)
    return resumo


def conferir(con: duckdb.DuckDBPyConnection) -> None:
    falhas = con.execute("SELECT regra, falhas FROM qualidade.testes WHERE falhas > 0").fetchall()
    if falhas:
        raise QualidadeReprovada("; ".join(f"{regra}: {n}" for regra, n in falhas))


def _arquivos(pasta: Path, origem: Origem) -> list[Path]:
    arquivos = sorted(pasta.glob(origem.arquivos))
    if not arquivos:
        raise FileNotFoundError(f"Nenhum {origem.arquivos} em {pasta}")
    formatos = [*LEITORES, ".zip"]
    if arquivos[0].suffix.lower() not in formatos:
        raise ValueError(f"Não sei ler {arquivos[0].name}. Formatos: {', '.join(formatos)}")
    return arquivos


def _leitura(
    con: duckdb.DuckDBPyConnection, origem: Origem, arquivos: list[Path], abertos: Path
) -> str:
    """A expressão que lê os arquivos da origem."""
    formato = arquivos[0].suffix.lower()
    if formato == ".zip":
        prontos = [p for a in arquivos for p in _abrir_zip(con, a, origem, abertos)]
        return f"read_parquet([{', '.join(map(_texto, prontos))}], union_by_name = true)"
    opcoes = f", {origem.opcoes}" if origem.opcoes else ""
    lista = ", ".join(map(_texto, arquivos))
    return f"{LEITORES[formato]}([{lista}], union_by_name = true{opcoes})"


def _abrir_zip(
    con: duckdb.DuckDBPyConnection, arquivo: Path, origem: Origem, abertos: Path
) -> list[Path]:
    """Cada CSV do zip vira um Parquet, um de cada vez, para não encher o disco."""
    abertos.mkdir(parents=True, exist_ok=True)
    opcoes = f", {origem.opcoes}" if origem.opcoes else ""
    prontos = []
    with zipfile.ZipFile(arquivo) as pacote:
        for membro in (m for m in pacote.namelist() if m.lower().endswith(".csv")):
            # Só o último pedaço do nome: quem fez o zip não escolhe onde ele grava
            solto = abertos / f"{arquivo.stem}__{Path(membro).name}"
            with pacote.open(membro) as entrada, solto.open("wb") as saida:
                shutil.copyfileobj(entrada, saida, 1 << 20)
            pronto = solto.with_suffix(".parquet")
            con.execute(
                f"COPY (SELECT * FROM read_csv({_texto(solto)}{opcoes})) "
                f"TO {_texto(pronto)} (FORMAT parquet, COMPRESSION zstd)"
            )
            solto.unlink()
            prontos.append(pronto)
    if not prontos:
        raise FileNotFoundError(f"Nenhum CSV dentro de {arquivo.name}")
    return prontos


def _texto(caminho: Path) -> str:
    return "'" + str(caminho).replace("'", "''") + "'"


def main() -> None:
    leitor = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    leitor.add_argument("pasta_bruta", type=Path)
    args = leitor.parse_args()
    for situacao, registros in construir(carregar(), args.pasta_bruta).items():
        print(f"{registros:>12,}  {situacao}".replace(",", "."))


if __name__ == "__main__":
    main()
