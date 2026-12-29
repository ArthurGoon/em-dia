"""Refaz cada gabarito por outro caminho e compara com o SQL de `perguntas.toml`.

    python avaliacao/conferir_gabarito.py dados/brutos

Lê os CSV oficiais direto dos zip, em Python puro: nenhum passo usa o pipeline nem o DuckDB.
Se o pipeline ou o SQL estiver errado, os dois lados discordam. Leva alguns minutos.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

# posição das colunas no arquivo oficial
MES, UF, SEGMENTO, CLIENTE, CNAE, PORTE, MODALIDADE, SUBMODALIDADE, ORIGEM, INDEXADOR, OPER = range(
    11
)
ATE_90, DE_91, A_VENCER, ACIMA_5400 = 11, 12, 17, 16
ATRASO_CURTO, ATRASO_LONGO, VENCIDA, ATIVA, INADIMPLIDA, PROBLEMATICO = 18, 19, 20, 21, 22, 23
SOMADAS = (ATE_90, DE_91, ACIMA_5400, A_VENCER, ATRASO_CURTO, ATRASO_LONGO, ATIVA, INADIMPLIDA,
           PROBLEMATICO, VENCIDA)  # fmt: skip
CORTES = (SEGMENTO, CNAE, PORTE, MODALIDADE, SUBMODALIDADE, ORIGEM, INDEXADOR)
REGIOES = {
    "Norte": "AC AM AP PA RO RR TO",
    "Nordeste": "AL BA CE MA PB PE PI RN SE",
    "Centro-Oeste": "DF GO MS MT",
    "Sudeste": "ES MG RJ SP",
    "Sul": "PR RS SC",
}
COMPLETOS = ("2023-12", "2024-12", "2025-12", "2026-10")
PARCIAIS = (PORTE, MODALIDADE)  # nos outros meses, além do estado
REGIAO = {uf: regiao for regiao, ufs in REGIOES.items() for uf in ufs.split()}


def novo() -> dict:
    return defaultdict(float)


class Cubo:
    """Somas por (mês, cliente, coluna, valor da coluna). Cliente e coluna "" são o total."""

    def __init__(self) -> None:
        self.somas = defaultdict(novo)

    def ler(self, pasta: Path) -> None:
        for caminho in sorted(pasta.glob("scrdata_*.zip")):
            with zipfile.ZipFile(caminho) as pacote:
                for nome in sorted(pacote.namelist()):
                    with pacote.open(nome) as cru:
                        self._mes(io.TextIOWrapper(cru, encoding="utf-8-sig", newline=""))
                    print("lido", nome, file=sys.stderr, flush=True)

    def _mes(self, texto) -> None:
        linhas = csv.reader(texto, delimiter=";")
        cabecalho = next(linhas)
        assert cabecalho[ATIVA] == "carteira_ativa" and cabecalho[OPER] == "numero_de_operacoes"
        for x in linhas:
            mes, cliente = x[MES][:7], x[CLIENTE]
            valores = [(c, float(x[c].replace(".", "").replace(",", "."))) for c in SOMADAS]
            operacoes = int(x[OPER])
            valores.append(("sem_contagem", valores[6][1] if operacoes < 0 else 0.0))
            valores.append(("operacoes", max(operacoes, 0)))
            valores.append(("com_contagem", valores[6][1] if operacoes >= 0 else 0.0))
            chaves = [("", ""), (UF, x[UF])]
            if mes in COMPLETOS:
                chaves.append(("regiao", REGIAO[x[UF]]))
            cortes = CORTES if mes in COMPLETOS else PARCIAIS
            chaves += [(c, " ".join(x[c].split())) for c in cortes]
            for coluna, valor in chaves:
                for quem in ("", cliente):
                    soma = self.somas[mes, quem, coluna, valor]
                    for c, v in valores:
                        soma[c] += v

    def v(self, mes: str, medida=ATIVA, cliente="", coluna="", valor="") -> float:
        soma = self.somas.get((mes, cliente, coluna, valor))
        if soma is None:
            raise KeyError((mes, cliente, coluna, valor))
        return soma[medida]

    def taxa(self, mes: str, cliente="", coluna="", valor="", cima=INADIMPLIDA) -> float:
        onde = (cliente, coluna, valor)
        return 100 * self.v(mes, cima, *onde) / self.v(mes, ATIVA, *onde)

    def ordem(self, mes: str, conta, cliente="", coluna=UF, fora=()) -> list:
        """Valores da coluna, do maior para o menor segundo `conta(valor)`."""
        nomes = [k[3] for k in self.somas if k[:3] == (mes, cliente, coluna) and k[3] not in fora]
        return sorted(nomes, key=conta, reverse=True)

    def meses(self, ano="") -> list:
        return sorted({k[0] for k in self.somas if k[0].startswith(ano)})


def esperados(b: Cubo) -> dict:
    """Uma conta por pergunta, escrita sem olhar para o SQL."""
    d23, d24, d25, out, jan = "2023-12", "2024-12", "2025-12", "2026-10", "2025-01"
    ultimo = b.meses()[-1]
    v, taxa, ordem = b.v, b.taxa, b.ordem
    consignado = "Crédito pessoal - com consignação em folha de pagam."
    sem_consig = "Crédito pessoal - sem consignação em folha de pagam."
    rico = "Acima de 20 salários mínimos"
    rotativo = "Crédito rotativo vinculado a cartão de crédito"
    rural = next(
        k[3] for k in b.somas if k[2] == MODALIDADE and k[3].startswith("Financiamentos rurais")
    )

    def saldo(mes, cliente="", coluna=UF):
        return lambda x: v(mes, ATIVA, cliente, coluna, x)

    def calote(mes, cliente="", coluna=UF):
        return lambda x: taxa(mes, cliente, coluna, x)

    def cresce(a, z, *onde):
        return 100 * (v(z, ATIVA, *onde) / v(a, ATIVA, *onde) - 1)

    def acima(cliente):
        pais = taxa(out, cliente)
        return sum(taxa(out, cliente, UF, uf) > pais for uf in REGIAO)

    grandes = [
        s
        for s in ordem(d25, calote(d25, "PJ", CNAE), "PJ", CNAE, ("Não informados",))
        if v(d25, ATIVA, "PJ", CNAE, s) >= 10e9
    ]
    limpo = lambda m: re.sub(r" \(ex-.*\)$", "", m)  # noqa: E731
    return dificeis(b, rural, rico) | {
        "d01": v(ultimo),
        "d02": v(d23),
        "d03": v("2025-06", ATIVA, "PJ"),
        "d04": v(d25, ATIVA, "PF", UF, "SP"),
        "d05": ordem(out, saldo(out))[0],
        "d06": ordem(d25, saldo(d25, "", "regiao"), "", "regiao")[1],
        "d07": ordem(out, saldo(out))[::-1][:5],
        "d08": [limpo(m) for m in ordem(d24, saldo(d24, "", MODALIDADE), "", MODALIDADE)[:3]],
        "d09": v(d25, ATIVA, "", SEGMENTO, "Cooperativa"),
        "d10": v(out, ATIVA, "", SEGMENTO, "Fintech"),
        "d11": ordem(d25, saldo(d25, "PJ", CNAE), "PJ", CNAE)[0],
        "d12": ordem(out, saldo(out, "", SUBMODALIDADE), "", SUBMODALIDADE)[0],
        "d13": v(d25, ATIVA, "", SUBMODALIDADE, "Cheque especial"),
        "d14": v(out, ATIVA, "", SUBMODALIDADE, "Home Equity"),
        "d15": v(d25, ATIVA, "", MODALIDADE, rural),
        "d16": v(out, ATIVA, "", SUBMODALIDADE, consignado),
        "d17": v(out, ATE_90),
        "d18": v(d25, ACIMA_5400),
        "d19": sum(v(out, ATIVA, "", UF, uf) > 100e9 for uf in REGIAO),
        "d20": v(d25, ATIVA, "", INDEXADOR, "Índices de preços"),
        "d21": taxa(ultimo),
        "d22": taxa(d25, "PF"),
        "a01": 100 * v(out, ATIVA, "", UF, "SP") / v(out),
        "a02": 100 * v(d25, ATIVA, "", ORIGEM, "Com destinação específica") / v(d25),
        "a03": cresce(d24, d25),
        "a04": cresce(d23, d25, "PF"),
        "a05": ordem(out, calote(out, "", "regiao"), "", "regiao")[0],
        "a06": ordem(out, calote(out, "PF"), "PF")[:3],
        "a07": ordem(d25, calote(d25, "", SEGMENTO), "", SEGMENTO)[0],
        "a08": ordem(out, calote(out, "PJ", PORTE), "PJ", PORTE, ("Indisponível",))[0],
        "a09": ordem(out, calote(out, "PF", PORTE), "PF", PORTE, ("Indisponível",))[0],
        "a10": grandes[-1],
        "a11": taxa(out) - taxa(d24),
        "a12": taxa(d25, "PJ", PORTE, "Micro") - taxa(d23, "PJ", PORTE, "Micro"),
        "a13": ordem(d25, lambda u: taxa(d25, "PF", UF, u) - taxa(d24, "PF", UF, u), "PF")[0],
        "a14": limpo(
            ordem(
                d25,
                lambda m: v(d25, ATIVA, "", MODALIDADE, m) - v(d24, ATIVA, "", MODALIDADE, m),
                "",
                MODALIDADE,
            )[0]
        ),
        "a15": max(b.meses(), key=taxa),
        "a16": min(b.meses(), key=lambda m: taxa(m, "PF")),
        "a17": 100 * (v(out, ATE_90, "PJ") + v(out, DE_91, "PJ")) / v(out, A_VENCER, "PJ"),
        "a18": taxa(out, "PF", cima=ATRASO_CURTO),
        "a19": [taxa(d23), taxa(d24), taxa(d25)],
        "a20": [v(d25, ATIVA, "PF"), v(d25, ATIVA, "PJ")],
        "a21": acima("PJ"),
        "a22": acima("PF"),
        "a23": taxa(d25, "", SUBMODALIDADE, rotativo),
        "a24": taxa(out, "", SUBMODALIDADE, sem_consig),
        "t01": v(d24),
        "t02": v(d25, ATIVA, "PJ"),
        "t03": [v(d23), v(d24), v(d25)],
        "t04": taxa(d25),
        "t05": v("2026-03"),
        "t06": sum(v(m, ATIVA, "", UF, "RJ") for m in b.meses("2025")) / 12,
        "t07": taxa(out, "PJ", "regiao", "Nordeste"),
        "t08": taxa(d25, "PJ", "regiao", "Sudeste"),
        "t09": v(d25, "operacoes"),
        "t10": taxa(out, "PJ", cima="sem_contagem"),
        "t11": v(out, INADIMPLIDA),
        "t12": v(out, ATRASO_LONGO),
        "t13": v(d25) - v(d24),
        "t14": cresce(d23, d24, "", UF, "PR"),
        "t15": ordem(d24, calote(d24, "PF", CNAE), "PF", CNAE)[0],
        "t16": ordem(d25, calote(d25, "PJ"), "PJ")[0],
        "t17": taxa(d25, "PF", PORTE, rico) - taxa(d24, "PF", PORTE, rico),
        "t18": taxa(jan, cima=PROBLEMATICO) - taxa(d24, cima=PROBLEMATICO),
        "t19": 100 * v(out, ATIVA, "PF", PORTE, "Indisponível") / v(out, ATIVA, "PF"),
        "t20": taxa(out, "PF", MODALIDADE, rural),
    }


def dificeis(b: Cubo, rural: str, rico: str) -> dict:
    """As perguntas em que a base engana."""
    d23, d24, d25, out = "2023-12", "2024-12", "2025-12", "2026-10"
    v, taxa = b.v, b.taxa

    def piores(cliente, coluna=UF, fora=()):
        return b.ordem(out, lambda x: taxa(out, cliente, coluna, x), cliente, coluna, fora)

    def mudou(a, z, *onde, cima=INADIMPLIDA):
        return taxa(z, *onde, cima=cima) - taxa(a, *onde, cima=cima)

    def cresce(a, z, medida, *onde):
        return 100 * (v(z, medida, *onde) / v(a, medida, *onde) - 1)

    def porte(nome):
        return ("PJ", PORTE, nome)

    cartoes = [
        k[3]
        for k in b.somas
        if k[:3] == (out, "PF", SUBMODALIDADE) and re.search("cartão", k[3], re.IGNORECASE)
    ]
    cartao = lambda m: sum(v(out, m, "PF", SUBMODALIDADE, c) for c in cartoes)  # noqa: E731
    setores = [s for s in piores("PJ", CNAE) if v(out, ATIVA, "PJ", CNAE, s) > 1e9]
    ganho = lambda x: v(d25, ATIVA, "PF", PORTE, x) - v(d24, ATIVA, "PF", PORTE, x)  # noqa: E731
    arrendamento = ("", MODALIDADE, "Operações de arrendamento")
    return {
        "h01": piores("", "regiao")[0],
        "h02": piores("PF", SEGMENTO)[0],
        "h03": piores("PJ")[:3],
        "h04": setores[0],
        "h05": piores("PJ", PORTE)[0],
        "h06": piores("")[-1],
        "h07": piores("PF", CNAE)[-1],
        "h08": v(out, "com_contagem", "PJ") / v(out, "operacoes", "PJ"),
        "h09": v(out, "operacoes", *arrendamento),
        "h10": v(out, "operacoes", "PJ", SEGMENTO, "Desenvolvimento/Fomento"),
        "h11": taxa(out, "PJ", UF, "AC", cima="sem_contagem"),
        "h12": v(d24, ATIVA, "PF"),
        "h13": taxa("2025-06", "PF"),
        "h14": v(d25, INADIMPLIDA, "", MODALIDADE, rural),
        "h15": [v(m) for m in ("2025-03", "2025-06", "2025-09", d25)],
        "h16": v(d25, ATIVA, "PJ") - v(d24, ATIVA, "PJ"),
        "h17": mudou(d24, d25, "PF", PORTE, rico),
        "h18": cresce(d24, d25, ATIVA, *porte("Pequeno")),
        "h19": b.ordem(d25, ganho, "PF", PORTE)[0],
        "h20": cresce("2026-02", "2026-04", ATIVA, *porte("Grande")),
        "h21": mudou("2025-06", "2025-09", *porte("Médio")),
        "h22": cresce(d24, d25, PROBLEMATICO),
        "h23": mudou(d23, d25, "PJ", cima=PROBLEMATICO),
        "h24": [taxa(m, "PF", cima=PROBLEMATICO) for m in (d24, d25)],
        "h25": v(out, INADIMPLIDA, "PF"),
        "h26": 100 * cartao(INADIMPLIDA) / cartao(ATIVA),
        "h27": 100 * (v(out, ATE_90, "PF") + v(out, DE_91, "PF")) / v(out, A_VENCER, "PF"),
        "h28": 100 * v(out, ATRASO_LONGO, "PJ") / v(out, VENCIDA, "PJ"),
        "h29": sum(taxa(m, "PJ") > 2.5 for m in b.meses("2025")),
        "h30": taxa(out, "", MODALIDADE, "Financiamentos imobiliários"),
    }


def igual(a: object, b: object) -> bool:
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1)
    return a == b


def main() -> None:
    from rodar import gabarito, ler_perguntas

    from motor.banco import Banco
    from motor.base import carregar

    cubo = Cubo()
    cubo.ler(Path(sys.argv[1]))
    contas = esperados(cubo)
    banco = Banco(carregar())
    com_sql = [p for p in ler_perguntas(banco.base)["pergunta"] if "sql" in p]
    ruins = 0
    for p in com_sql:
        do_sql, conta = gabarito(banco, p), contas.pop(p["id"], None)
        conta = conta if isinstance(conta, list) else [conta]
        certo = len(conta) == len(do_sql) and all(map(igual, do_sql, conta))
        ruins += not certo
        print("ok  " if certo else "ERRO", p["id"], json.dumps(do_sql, ensure_ascii=False),
              "" if certo else f"| outra conta: {conta}")  # fmt: skip
    print(f"{len(com_sql) - ruins} de {len(com_sql)} gabaritos iguais por dois caminhos")
    sys.exit(bool(ruins or contas))


if __name__ == "__main__":
    main()
