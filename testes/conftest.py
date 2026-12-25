"""Uma papelaria inventada, com os defeitos de uma base real, montada pelo pipeline de verdade."""

from __future__ import annotations

import csv
from dataclasses import replace
from pathlib import Path

import duckdb
import pytest

from motor.banco import Banco
from motor.base import carregar
from motor.metricas import CamadaMetricas
from motor.pipeline import construir

PASTA = Path(__file__).parent / "base_inventada"

PADRAO = {
    "data": "2024-03-05", "loja": "Centro", "uf": "SP", "categoria": "Caderno",
    "canal": "balcão", "valor": "10.50", "entrega": "no prazo",
}  # fmt: skip
PR = {"uf": "PR"}
# (quantas, o que muda em relação à venda padrão)
VENDAS_2024 = [
    (20, {}),
    (10, {"entrega": "atrasada", "canal": "site", "valor": "30.25"}),
    (4, {"entrega": ""}),
    # O Paraná quase só registra a entrega que atrasou: 9 atrasadas, 1 no prazo, 20 em branco
    (9, PR | {"entrega": "atrasada"}),
    (1, PR),
    (20, PR | {"entrega": ""}),
    (3, {"loja": "Praia", "uf": "BA", "categoria": "Caneta"}),
    (1, {"canal": ""}),
    # descartadas
    (2, {"valor": ""}),
    (1, {"data": "2031-03-05"}),
]
VENDAS_2023 = [(12, {"data": "2023-12-31"})]
ACEITAS = 80


def _gravar_csv(caminho: Path, vendas: list[tuple[int, dict]]) -> None:
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, PADRAO)
        escritor.writeheader()
        for vezes, muda in vendas:
            escritor.writerows([PADRAO | muda] * vezes)


@pytest.fixture(scope="session")
def pasta_bruta(tmp_path_factory) -> Path:
    pasta = tmp_path_factory.mktemp("bruto")
    _gravar_csv(pasta / "vendas_2023.csv", VENDAS_2023)
    _gravar_csv(pasta / "vendas_2024.csv", VENDAS_2024)
    duckdb.execute(
        "COPY (SELECT TIMESTAMP '2024-03-31 18:00:00' AS momento, 'Centro' AS loja, 'SP' AS uf "
        f"FROM range(5)) TO '{pasta / 'atendimentos.parquet'}' (FORMAT parquet)"
    )
    return pasta


@pytest.fixture(scope="session")
def base(pasta_bruta, tmp_path_factory):
    base = replace(carregar(PASTA), arquivo=tmp_path_factory.mktemp("base") / "teste.duckdb")
    construir(base, pasta_bruta, memoria="500MB")
    return base


@pytest.fixture(scope="session")
def banco(base):
    banco = Banco(base)
    yield banco
    banco.fechar()


@pytest.fixture(scope="session")
def camada(banco) -> CamadaMetricas:
    return CamadaMetricas(banco)
