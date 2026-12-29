"""O mesmo agente sobre o arquivo do Banco Central, sem nada deste projeto: é a comparação.

    python avaliacao/arquivo_original.py dados/brutos
    python avaliacao/rodar.py --conjunto dificil --modelo claude-haiku-5-5 --configuracao arquivo

Junta os meses em uma tabela só, com os nomes, os tipos e os códigos que vieram no arquivo. O
agente recebe as mesmas regras de resposta, mais tempo e mais passos. Ficam de fora a limpeza, a
explicação das colunas, as definições e os avisos sobre os dados.
"""

from __future__ import annotations

import shutil
import sys
from dataclasses import replace
from pathlib import Path

import duckdb

from motor.agente import Agente
from motor.banco import Banco
from motor.base import Base, carregar
from motor.modelos import criar
from motor.pipeline import _arquivos, _leitura

TABELA = "scrdata"
PASSOS, SEGUNDOS = 14, 60.0  # no padrão são 8 passos e 10 segundos


def caminho(base: Base) -> Path:
    return base.arquivo.with_name("original.duckdb")


def juntar(base: Base, pasta: Path) -> None:
    """O DuckDB adivinha os tipos, como para qualquer pessoa que abrisse o arquivo."""
    origem = replace(base.origens[0], opcoes="")
    abertos = caminho(base).with_suffix(".abertos")
    caminho(base).unlink(missing_ok=True)
    with duckdb.connect(str(caminho(base))) as con:
        con.execute("SET memory_limit = '2GB'")
        con.execute("SET threads = 2")
        leitura = _leitura(con, origem, _arquivos(pasta, origem), abertos)
        con.execute(f"CREATE TABLE {TABELA} AS SELECT * FROM {leitura}")
    shutil.rmtree(abertos, ignore_errors=True)


def montar(modelo: str, base: Base) -> Agente:
    with duckdb.connect(str(caminho(base)), read_only=True) as con:
        colunas = {nome: tipo for nome, tipo, *_ in con.execute(f"DESCRIBE {TABELA}").fetchall()}
    descricao = "Arquivo SCR.data do Banco Central, como foi publicado, com todos os meses juntos."
    crua = replace(
        base,
        arquivo=caminho(base),
        esquema={TABELA: {"_tabela": descricao, **colunas}},
        instrucoes=base.instrucoes[:2],  # só o formato da resposta, que a correção exige
        ausentes=(),
        alertas=(),
    )
    return Agente(criar(modelo), Banco(crua, SEGUNDOS), limite_passos=PASSOS)


if __name__ == "__main__":
    juntar(carregar(), Path(sys.argv[1]))
