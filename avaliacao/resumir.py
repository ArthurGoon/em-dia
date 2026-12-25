"""Junta os resultados em uma tabela, com intervalo de confiança.

    python avaliacao/resumir.py [--conjunto teste] [--rodada 1]

Lê todos os modelos que tiverem as três rodadas completas em `resultados/`. Grava
`resultados/resumo.json` (números) e `resultados/respostas.json` (pergunta a pergunta).
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
from pathlib import Path

from pontuar import intervalo, mcnemar
from rodar import RESULTADOS, ler_perguntas, nota_da

from motor.base import carregar

CONFIGURACOES = {
    "esquema": "Só o esquema das tabelas",
    "glossario": "Esquema e definições em texto",
    "metricas": "Camada de métricas",
    "verificacao": "Camada de métricas e verificação",
}
RODADAS = ("esquema", "glossario", "verificacao")
PARES = (
    ("esquema", "glossario"),
    ("glossario", "metricas"),
    ("esquema", "metricas"),
    ("metricas", "verificacao"),
)


def ler(arquivo: Path, configuracao: str, perguntas: dict, sinonimos: dict) -> dict[str, dict]:
    """Respostas de uma configuração, com a nota refeita a partir do que foi guardado."""
    saida = {}
    for texto in arquivo.read_text(encoding="utf-8").splitlines():
        r = json.loads(texto)
        # "metricas" é o rascunho da rodada "verificacao": mesma resposta, antes da conferência
        rascunho = configuracao == "metricas"
        final, passos = r["rascunho"] if rascunho else r["final"], r["passos"]
        if rascunho:
            corte = next((i for i, p in enumerate(passos) if p["acao"] == "conferir"), len(passos))
            passos = passos[:corte]
        saida[r["id"]] = {
            "certo": nota_da(perguntas[r["id"]], r["esperado"], final, sinonimos),
            "conta_certa": nota_da(
                {c: v for c, v in perguntas[r["id"]].items() if not c.endswith("_dizer")},
                r["esperado"],
                final,
                sinonimos,
            ),
            "final": final,
            "esperado": r["esperado"],
            "custo": sum(p["custo_usd"] for p in passos),
            "segundos": sum(p["segundos_modelo"] + p["segundos_banco"] for p in passos),
            "chamadas": sum(1 for p in passos if p["tokens_saida"]),
        }
    return saida


def resumir(respostas: dict[str, dict], perguntas: dict) -> dict:
    certas = [r["certo"] for r in respostas.values()]
    respondiveis = [r for i, r in respostas.items() if perguntas[i]["tipo"] != "recusa"]
    para_recusar = [r for i, r in respostas.items() if perguntas[i]["tipo"] == "recusa"]
    tempos = sorted(r["segundos"] for r in respostas.values())
    niveis: dict[str, list[bool]] = {}
    for i, r in respostas.items():
        niveis.setdefault(perguntas[i]["nivel"], []).append(r["certo"])

    def recusadas(grupo: list[dict]) -> list[int]:
        return [sum(r["final"]["tipo"] == "recusa" for r in grupo), len(grupo)]

    return {
        "certas": sum(certas),
        "total": len(certas),
        "sem_parecidas": [
            sum(r["certo"] for i, r in respostas.items() if "parecida_com" not in perguntas[i]),
            sum("parecida_com" not in perguntas[i] for i in respostas),
        ],
        "intervalo": [round(100 * x, 1) for x in intervalo(sum(certas), len(certas))],
        "niveis": {n: [sum(v), len(v)] for n, v in niveis.items()},
        "recusas_certas": recusadas(para_recusar),
        "recusas_erradas": recusadas(respondiveis),
        "erradas_com_confianca": sum(
            not r["certo"] and r["final"]["tipo"] == "resposta" for r in respostas.values()
        ),
        # destas, quantas tinham a conta certa e só faltou o aviso que muda a leitura
        "faltou_so_o_aviso": sum(not r["certo"] and r["conta_certa"] for r in respostas.values()),
        "sem_resposta": sum(r["final"]["tipo"] == "falha" for r in respostas.values()),
        "custo_por_pergunta_usd": round(statistics.mean(r["custo"] for r in respostas.values()), 5),
        "segundos_mediana": round(statistics.median(tempos), 1),
        "segundos_p95": round(tempos[int(0.95 * (len(tempos) - 1))], 1),
        "chamadas_media": round(statistics.mean(r["chamadas"] for r in respostas.values()), 1),
    }


def comparar(antes: dict[str, dict], depois: dict[str, dict]) -> dict:
    """As mesmas perguntas nas duas configurações: quantas a mudança consertou e estragou."""
    comuns = antes.keys() & depois.keys()
    ganhou = sum(depois[i]["certo"] > antes[i]["certo"] for i in comuns)
    perdeu = sum(depois[i]["certo"] < antes[i]["certo"] for i in comuns)
    return {"consertou": ganhou, "estragou": perdeu, "p": round(mcnemar(ganhou, perdeu), 4)}


def juntar(pasta: Path, arquivo: dict, conjunto: str = "teste", rodada: int = 1) -> dict:
    """Resumo e respostas de cada modelo. Modelo com rodada incompleta fica de fora, com aviso."""
    perguntas = {p["id"]: p for p in arquivo["pergunta"]}
    sinonimos = arquivo.get("sinonimos", {})
    lista = sorted(
        (p for p in perguntas.values() if p["conjunto"] == conjunto),
        key=lambda p: arquivo["niveis"].index(p["nivel"]),
    )
    fim = f"_{RODADAS[0]}_{rodada}.jsonl"
    modelos = sorted(
        a.name.removeprefix(f"{conjunto}_").removesuffix(fim)
        for a in pasta.glob(f"{conjunto}_*{fim}")
    )
    saida: dict = {"modelos": {}, "gasto": {}, "pares": {}, "respostas": {}, "avisos": []}
    certas: dict = {}
    for modelo in modelos:
        tudo = {}
        for c in CONFIGURACOES:
            origem = "verificacao" if c == "metricas" else c
            caminho = pasta / f"{conjunto}_{modelo}_{origem}_{rodada}.jsonl"
            tudo[c] = ler(caminho, c, perguntas, sinonimos) if caminho.exists() else {}
        faltam = {c: len(lista) - len(r) for c, r in tudo.items() if len(r) != len(lista)}
        if faltam:
            saida["avisos"].append(f"{modelo} ficou de fora, faltam respostas: {faltam}")
            continue
        saida["modelos"][modelo] = {c: resumir(r, perguntas) for c, r in tudo.items()}
        saida["gasto"][modelo] = gasto(pasta, conjunto, modelo, rodada)
        certas[modelo] = {c: {i: x["certo"] for i, x in r.items()} for c, r in tudo.items()}
        saida["pares"][modelo] = {f"{a} para {d}": comparar(tudo[a], tudo[d]) for a, d in PARES}
        saida["respostas"][modelo] = [
            {
                "id": p["id"],
                "nivel": p["nivel"],
                "texto": p["texto"],
                "esperado": tudo["esquema"][p["id"]]["esperado"] or "recusar",
                **{
                    c: {"certo": r[p["id"]]["certo"], "disse": _disse(r[p["id"]]["final"])}
                    for c, r in tudo.items()
                },
            }
            for p in lista
        ]
    saida["entre_modelos"] = entre_modelos(certas)
    return saida


def gasto(pasta: Path, conjunto: str, modelo: str, rodada: int) -> dict:
    """O que as três rodadas de um modelo custaram. Tentativa que falhou não entra."""
    chamadas, custo, segundos, relogio = 0, 0.0, 0.0, 0
    for c in RODADAS:
        texto = (pasta / f"{conjunto}_{modelo}_{c}_{rodada}.jsonl").read_text(encoding="utf-8")
        linhas = [json.loads(x) for x in texto.splitlines()]
        passos = [p for r in linhas for p in r["passos"]]
        chamadas += sum(1 for p in passos if p["tokens_saida"])
        custo += sum(p["custo_usd"] for p in passos)
        segundos += sum(p["segundos_modelo"] for p in passos)
        relogio += _relogio(sorted(r["relogio"] for r in linhas if "relogio" in r))
    return {
        "chamadas": chamadas,
        "custo_usd": round(custo, 2),
        "minutos_de_modelo": round(segundos / 60, 1),
        "minutos_de_relogio": round(relogio / 60, 1),
    }


def _relogio(horas: list[list[int]]) -> int:
    """Segundos com alguma pergunta em andamento. Pausa entre uma e outra não conta."""
    total, fim = 0, 0
    for comeco, termino in horas:
        total += max(0, termino - max(comeco, fim))
        fim = max(fim, termino)
    return total


def entre_modelos(certas: dict[str, dict[str, dict[str, bool]]]) -> dict:
    """Compara dois modelos nas mesmas perguntas, em cada configuração."""
    saida = {}
    for a, b in itertools.combinations(sorted(certas), 2):
        for c in CONFIGURACOES:
            antes = {i: {"certo": v} for i, v in certas[a][c].items()}
            depois = {i: {"certo": v} for i, v in certas[b][c].items()}
            saida[f"{a} para {b}, {c}"] = comparar(antes, depois)
    return saida


def _disse(final: dict) -> object:
    return final["valores"] if final["tipo"] == "resposta" else final["tipo"]


def tabela(resumo: dict) -> str:
    linhas = [
        "| Modelo | Configuração | Acertos | Intervalo de 95% | Sem as parecidas "
        "| Errou calado (só faltou o aviso) | Recusas certas | Recusas erradas "
        "| US$ por mil perguntas | Tempo mediano |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for modelo, configuracoes in resumo["modelos"].items():
        for c, r in configuracoes.items():
            baixo, alto = r["intervalo"]
            custo = f"{1000 * r['custo_por_pergunta_usd']:.2f}".replace(".", ",")
            tempo = f"{r['segundos_mediana']:.1f} s".replace(".", ",")
            linhas.append(
                f"| {modelo} | {CONFIGURACOES[c]} | {r['certas']} de {r['total']} "
                f"({100 * r['certas'] / r['total']:.0f}%) | {baixo:.0f}% a {alto:.0f}% "
                f"| {r['sem_parecidas'][0]} de {r['sem_parecidas'][1]} "
                f"| {r['erradas_com_confianca']} ({r['faltou_so_o_aviso']}) "
                f"| {r['recusas_certas'][0]} de "
                f"{r['recusas_certas'][1]} | {r['recusas_erradas'][0]} de "
                f"{r['recusas_erradas'][1]} | {custo} | {tempo} |"
            )
    linhas.append("")
    for modelo, g in resumo["gasto"].items():
        linhas.append(
            f"{modelo}: {g['chamadas']} chamadas, {g['minutos_de_modelo']} min de modelo, "
            f"{g['minutos_de_relogio']} min de relógio, US$ {g['custo_usd']}"
        )
    for modelo, pares in resumo["pares"].items():
        for par, r in pares.items():
            linhas.append(
                f"{modelo}, {par}: consertou {r['consertou']}, estragou {r['estragou']}, "
                f"p = {r['p']}"
            )
    for par, r in resumo["entre_modelos"].items():
        linhas.append(f"{par}: ganhou {r['consertou']}, perdeu {r['estragou']}, p = {r['p']}")
    return "\n".join(linhas + resumo["avisos"])


def main() -> None:
    leitor = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    leitor.add_argument("--conjunto", choices=("dev", "teste"), default="teste")
    leitor.add_argument("--rodada", type=int, default=1)
    args = leitor.parse_args()
    resumo = juntar(RESULTADOS, ler_perguntas(carregar()), args.conjunto, args.rodada)
    _gravar(RESULTADOS / "respostas.json", resumo.pop("respostas"))
    _gravar(RESULTADOS / "resumo.json", resumo)
    print(tabela(resumo))


def _gravar(caminho: Path, dados: dict) -> None:
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
