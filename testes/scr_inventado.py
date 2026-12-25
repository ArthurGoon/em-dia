"""DADOS INVENTADOS no formato do SCR.data versão 2. Só para testar o pipeline.

O desenho é o do arquivo oficial: ponto e vírgula, aspas, vírgula decimal, marca de ordem de
bytes no começo, -1 quando a contagem não é informada e nomes com espaço sobrando.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
FAIXAS = [
    "a_vencer_ate_90_dias", "a_vencer_de_91_ate_360_dias", "a_vencer_de_361_ate_1080_dias",
    "a_vencer_de_1081_ate_1800_dias", "a_vencer_de_1801_ate_5400_dias",
    "a_vencer_acima_de_5400_dias",
]  # fmt: skip
COLUNAS = [
    "data_base", "uf", "segmento", "cliente", "cnae_ocupacao", "porte", "modalidade",
    "submodalidade", "origem", "indexador", "numero_de_operacoes", *FAIXAS, "carteira_a_vencer",
    "vencido_de_15_ate_90_dias", "vencido_acima_de_90_dias", "carteira_vencida", "carteira_ativa",
    "carteira_inadimplencia", "ativo_problematico",
]  # fmt: skip
RURAL = "Financiamentos rurais  (ex-financiamentos rurais e agroindustriais)"
CONSIGNADO = "Crédito pessoal - com consignação em folha de pagam."
# segmento, cliente, perfil, porte, modalidade, submodalidade, origem, indexador
TIPOS = [
    ("Banco", "PF", "Aposentado/pensionista", "Até 1 salário mínimo", "Empréstimos", CONSIGNADO,
     "Sem destinação específica", "Prefixado"),
    ("Cooperativa", "PF", "Autônomo", "Indisponível", RURAL, "Custeio ",
     "Com destinação específica", "Prefixado"),
    ("Banco", "PJ", "Construção", "Micro", "Empréstimos", "Conta Garantida",
     "Sem destinação específica", "Flutuantes"),
    ("Fintech", "PJ", "Não informados", "Grande", "Empréstimos", "Conta Garantida",
     "Sem destinação específica", "Flutuantes"),
]  # fmt: skip
MESES = ["2024-11-30", "2024-12-31", "2025-01-31"]
MILHAO = 1e6


def _linha(mes: str, uf: str, i: int, divide: int = 1) -> list[str]:
    """Trinta bilhões por linha. São Paulo pesa dez vezes mais e atrasa menos."""
    peso = 10 if uf == "SP" else 1
    milhao = MILHAO / divide
    a_vencer = 30_000 * milhao * peso * (1 + 0.1 * MESES.index(mes))
    faixas = [a_vencer * p for p in (0.1, 0.2, 0.3, 0.2, 0.15, 0.05)]
    curto = 100 * milhao * peso
    longo = 200 * milhao * (1 if uf == "SP" else 3) * peso * (3 if TIPOS[i][3] == "Micro" else 1)
    ativa = a_vencer + curto + longo
    valores = [*faixas, a_vencer, curto, longo, curto + longo, ativa, 2 * longo, 3 * longo]
    contagem = "-1" if TIPOS[i][0] == "Fintech" else str(1000 * peso)
    return [mes, uf, *TIPOS[i], contagem, *(f"{v:.2f}".replace(".", ",") for v in valores)]


def gravar(pasta: Path, linhas_extras: list[list[str]] | None = None, divide: int = 1) -> None:
    """Um zip por ano, com um CSV por mês, como o Banco Central publica."""
    for ano in sorted({m[:4] for m in MESES}):
        with zipfile.ZipFile(pasta / f"scrdata_{ano}.zip", "w") as pacote:
            for mes in (m for m in MESES if m.startswith(ano)):
                linhas = [_linha(mes, uf, i, divide) for uf in UFS for i in range(len(TIPOS))]
                if mes == MESES[-1]:
                    linhas += linhas_extras or []
                texto = ";".join(COLUNAS) + "\n"
                texto += "".join(";".join(f'"{c}"' for c in linha) + "\n" for linha in linhas)
                nome = f"scrdata_{mes[:4]}{mes[5:7]}.csv"
                pacote.writestr(nome, "\ufeff" + texto)
