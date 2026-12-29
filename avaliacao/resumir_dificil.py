"""Resume a prova difícil: o mesmo agente com a base deste projeto e só com o arquivo original.

    python avaliacao/resumir_dificil.py

Lê `resultados/dificil_<modelo>_<configuracao>_<rodada>.jsonl` e grava `resultados/dificil.json`.
"""

from __future__ import annotations

import itertools
import json
import re
import statistics
from collections import Counter

from pontuar import intervalo, mcnemar
from rodar import RESULTADOS, ler_perguntas, nota_da

from motor.base import carregar


def situacao(pergunta: dict, r: dict, sinonimos: dict) -> str:
    """certa, sem_aviso (o número está certo e falta o que muda a leitura), recusou ou errada."""
    if nota_da(pergunta, r["esperado"], r["final"], sinonimos):
        return "certa"
    so_conta = {c: v for c, v in pergunta.items() if not c.endswith("_dizer")}
    if nota_da(so_conta, r["esperado"], r["final"], sinonimos):
        return "sem_aviso"
    return "errada" if r["final"]["tipo"] == "resposta" else "recusou"


def juntar(arquivo: dict) -> dict:
    perguntas = {p["id"]: p for p in arquivo["pergunta"] if p["conjunto"] == "dificil"}
    sinonimos = arquivo.get("sinonimos", {})
    rodadas, primeira = {}, {}
    for caminho in sorted(RESULTADOS.glob("dificil_*.jsonl")):
        partes = re.fullmatch(r"dificil_(.+)_([a-z]+)_(\d+)", caminho.stem)
        if not partes:
            continue
        linhas = [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines()]
        if len(linhas) != len(perguntas):
            print(f"{caminho.name} incompleto: {len(linhas)} de {len(perguntas)}")
            continue
        nomes = {r["id"]: situacao(perguntas[r["id"]], r, sinonimos) for r in linhas}
        contagem = Counter(nomes.values())
        chave = f"{partes[1]} {partes[2]}"
        if chave not in primeira:
            primeira[chave] = {r["id"]: (nomes[r["id"]], r["final"], r["esperado"]) for r in linhas}
        rodadas.setdefault(chave, []).append(
            {
                "rodada": int(partes[3]),
                **{s: contagem[s] for s in ("certa", "sem_aviso", "recusou", "errada")},
                "total": len(linhas),
                "intervalo": [round(100 * x, 1) for x in intervalo(contagem["certa"], len(linhas))],
                "custo_por_mil_usd": round(
                    1000 * statistics.mean(r["custo_usd"] for r in linhas), 2
                ),
                "passos": round(statistics.mean(len(r["passos"]) for r in linhas), 1),
            }
        )
    acertou = {c: {i for i, x in r.items() if x[0] == "certa"} for c, r in primeira.items()}
    pares = {}
    for sem, com in itertools.product(acertou, repeat=2):
        if sem.endswith("arquivo") and com.endswith("metricas"):
            ganhou, perdeu = len(acertou[com] - acertou[sem]), len(acertou[sem] - acertou[com])
            p = round(mcnemar(ganhou, perdeu), 4)
            pares[f"{sem} para {com}"] = {"ganhou": ganhou, "perdeu": perdeu, "p": p}
    respostas = [
        {
            "id": i,
            "nivel": p["nivel"],
            "texto": p["texto"],
            "esperado": next(iter(primeira.values()))[i][2],
            **{
                c: {
                    "situacao": r[i][0],
                    "disse": r[i][1]["valores"] if r[i][1]["tipo"] == "resposta" else "recusa",
                }
                for c, r in primeira.items()
            },
        }
        for i, p in perguntas.items()
    ]
    return {"rodadas": rodadas, "pares": pares, "respostas": respostas}


if __name__ == "__main__":
    resumo = juntar(ler_perguntas(carregar()))
    texto = json.dumps(resumo, ensure_ascii=False, indent=1) + "\n"
    (RESULTADOS / "dificil.json").write_text(texto, encoding="utf-8")
    for chave, lista in resumo["rodadas"].items():
        for r in lista:
            print(chave, r)
    for par, r in resumo["pares"].items():
        print(par, r)
