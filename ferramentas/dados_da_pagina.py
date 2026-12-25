"""Gera os dados que a página lê, direto da base.

    python ferramentas/dados_da_pagina.py                      # séries e avaliação
    python ferramentas/dados_da_pagina.py --modelo NOME        # grava também as perguntas

A página não chama modelo nenhum: ela reproduz respostas gravadas, com cada consulta feita.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from motor.banco import Banco
from motor.base import carregar
from motor.metricas import CamadaMetricas
from motor.montagem import montar

RAIZ = Path(__file__).parents[1]
DADOS = RAIZ / "docs" / "dados"
TAXA = "100.0 * SUM(f.carteira_inadimplida) {filtro} / SUM(f.carteira_ativa) {filtro}"
JUNCOES = """FROM fato_carteira AS f
JOIN dim_mes AS m USING (data_base)
JOIN dim_cliente AS c USING (id_cliente)
JOIN dim_credito AS k USING (id_credito)
WHERE c.cliente = 'PF'"""

PERGUNTAS = {
    "rural": "Qual é a inadimplência do crédito rural das pessoas físicas?",
    "estado": "Qual estado tem a maior inadimplência de pessoas físicas?",
    "total": "Qual é a inadimplência de todo o crédito do Brasil?",
    "empresas": "Qual é a inadimplência das empresas?",
    "banco": "Qual banco tem a maior inadimplência do Brasil?",
}


def rural(banco: Banco) -> list[dict]:
    def taxa(sinal: str) -> str:
        return TAXA.format(filtro=f"FILTER (WHERE k.modalidade {sinal} 'Financiamentos rurais')")

    consulta = banco.consultar(
        f"SELECT m.ano_mes, {taxa('=')} AS rural, {taxa('<>')} AS resto\n{JUNCOES}\n"
        "GROUP BY m.ano_mes ORDER BY m.ano_mes"
    )
    return [{"mes": m, "rural": round(a, 2), "resto": round(b, 2)} for m, a, b in consulta.linhas]


def estados(banco: Banco) -> dict:
    datas = ("2023-12", "2024-12", "2025-12", "2026-10")
    consulta = banco.consultar(
        f"SELECT m.ano_mes, f.uf, {TAXA.format(filtro='')} AS taxa\n{JUNCOES}\n"
        f"AND m.ano_mes IN {datas} GROUP BY m.ano_mes, f.uf ORDER BY m.ano_mes, taxa DESC"
    )
    saida: dict = {d: [] for d in datas}
    for mes, uf, taxa in consulta.linhas:
        saida[mes].append([uf, round(taxa, 2)])
    nomes = banco.consultar("SELECT uf, estado, COUNT(*) FROM dim_uf GROUP BY uf, estado").linhas
    return {"datas": saida, "nomes": {uf: nome for uf, nome, _ in nomes}}


def gravar_perguntas(banco: Banco, modelo: str) -> list[dict]:
    agente = montar(modelo, banco, CamadaMetricas(banco), "verificacao")
    gravadas = []
    for chave, pergunta in PERGUNTAS.items():
        e = agente.perguntar(pergunta)
        passos = [
            {"acao": p.acao, "sql": p.sql, "tabela": p.tabela, "erro": p.erro} for p in e.passos
        ]
        gravadas.append(
            {
                "chave": chave,
                "pergunta": pergunta,
                "tipo": e.final.tipo,
                "texto": e.final.texto,
                "valores": e.final.valores,
                "sql": e.sql,
                "passos": passos,
                "segundos": round(e.segundos, 1),
            }
        )
        print(f"{chave}: {e.final.tipo} {e.final.valores} | {e.final.texto}\n{e.sql}\n")
    return gravadas


def gravar(nome: str, dados: object) -> None:
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + "\n"
    (DADOS / nome).write_text(texto, encoding="utf-8")


def main() -> None:
    leitor = argparse.ArgumentParser(description=__doc__)
    leitor.add_argument("--modelo", help="grava de novo as respostas às perguntas da página")
    args = leitor.parse_args()
    banco = Banco(carregar())
    DADOS.mkdir(parents=True, exist_ok=True)
    gravar("credito.json", {"rural": rural(banco), "estados": estados(banco)})
    resultados = RAIZ / "avaliacao" / "resultados"
    if (resultados / "resumo.json").exists():
        ler = lambda nome: json.loads((resultados / nome).read_text(encoding="utf-8"))  # noqa: E731
        gravar("avaliacao.json", {**ler("resumo.json"), "respostas": ler("respostas.json")})
    if args.modelo:
        gravar("perguntas.json", gravar_perguntas(banco, args.modelo))


if __name__ == "__main__":
    main()
