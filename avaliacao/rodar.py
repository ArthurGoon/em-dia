"""Faz as perguntas ao agente e guarda cada passo.

    python avaliacao/rodar.py --conjunto dev --modelo claude-haiku-5-5 --configuracao esquema

Pode parar e recomeçar: pergunta já respondida não é refeita. A configuração "verificacao"
guarda também a resposta antes da conferência, que é o resultado da configuração "metricas".
Assim as duas são comparadas sobre o mesmo rascunho.

O gabarito fica em `perguntas.toml`, na pasta da base. Formato:

    niveis = ["facil", "sem_resposta"]          # ordem das colunas no resumo
    [sinonimos]                                  # opcional
    ceara = "ce"
    [[pergunta]]
    id = "f01"
    nivel = "facil"
    conjunto = "teste"                           # ou "dev", usado para ajustar, ou "dificil"
    tipo = "numero"                              # numero, numeros, nome, lista_ordenada, recusa
    texto = "Quantas vendas houve?"
    sql = "SELECT COUNT(*) FROM fato_venda"      # não existe quando o tipo é recusa
    folga = 0.005                                # opcional: erro relativo aceito, em dinheiro
    precisa_dizer = "mudou|quebra"               # opcional: aviso que o texto precisa trazer
    nao_pode_dizer = "por causa"                 # opcional: causa que os dados não mostram
    tolerancia = 0.006                           # opcional: erro aceito em taxa, no lugar de 0,06
    tambem_vale = [12]                           # opcional: resposta de outra leitura da pergunta
    leitura = "media do ano"                     # que só vale se o texto disser que a usou
    parecida_com = "f02"                         # opcional: pergunta quase igual no outro conjunto
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import arquivo_original
from pontuar import pontuar

from motor.agente import Agente
from motor.banco import Banco
from motor.base import Base, carregar
from motor.metricas import CamadaMetricas
from motor.modelos import ModeloFalhou
from motor.montagem import CONFIGURACOES, montar

RESULTADOS = Path(__file__).parent / "resultados"
REGRAS = ("folga", "tolerancia", "precisa_dizer", "nao_pode_dizer")
CONJUNTOS = ("dev", "teste", "dificil")
TIPOS = ("numero", "numeros", "nome", "lista_ordenada", "recusa")
ESPERAS = (5, 30, 90)  # segundos entre tentativas quando o modelo falha


def ler_perguntas(base: Base) -> dict:
    return tomllib.loads((base.pasta / "perguntas.toml").read_text(encoding="utf-8"))


def versao_do_motor(base: Base) -> str:
    """Marca do código, da base descrita e das notas. No teste, todas as linhas têm a mesma."""
    raiz = Path(__file__).parents[1]
    arquivos = [
        *(raiz / "src").rglob("*.py"),
        *base.pasta.glob("*.toml"),
        *base.pasta.glob("sql/*"),
    ]
    arquivos.append(Path(__file__).with_name("pontuar.py"))
    return hashlib.sha256(b"".join(a.read_bytes() for a in sorted(arquivos))).hexdigest()[:12]


def gabarito(banco: Banco, pergunta: dict) -> list:
    """Primeira coluna do SQL escrito à mão. Passa pelas mesmas travas do agente."""
    if "sql" not in pergunta:
        return []
    linhas = banco.consultar(pergunta["sql"]).linhas
    return [str(v[0]) if hasattr(v[0], "isoformat") else v[0] for v in linhas]


def nota_da(pergunta: dict, esperado: list, final: dict, sinonimos: dict) -> bool:
    regras = {c: pergunta[c] for c in REGRAS if c in pergunta}
    if pontuar(pergunta["tipo"], esperado, final, sinonimos, **regras):
        return True
    if "tambem_vale" not in pergunta:
        return False
    regras["precisa_dizer"] = pergunta["leitura"]
    return pontuar(pergunta["tipo"], pergunta["tambem_vale"], final, sinonimos, **regras)


def conferir_perguntas(banco: Banco, arquivo: dict) -> list[str]:
    """Erros de escrita no arquivo de perguntas, sem chamar modelo nenhum."""
    erros, vistos = [], set()
    for p in arquivo["pergunta"]:
        nome = p.get("id", "sem id")
        for chave in (p.get("id"), p.get("texto")):
            if chave in vistos:
                erros.append(f"{nome}: repetida")
            vistos.add(chave)
        if p.get("nivel") not in arquivo["niveis"]:
            erros.append(f"{nome}: nível fora da lista")
        if p.get("conjunto") not in CONJUNTOS or p.get("tipo") not in TIPOS:
            erros.append(f"{nome}: conjunto ou tipo desconhecido")
        if ("sql" in p) == (p.get("tipo") == "recusa"):
            erros.append(f"{nome}: recusa não tem sql, e as outras precisam ter")
        elif "sql" in p and not gabarito(banco, p):
            erros.append(f"{nome}: o sql não devolve nada")
    return erros


def avaliar(
    agente: Agente,
    perguntas: list[dict],
    sinonimos: dict,
    saida: Path,
    paralelo: int = 3,
    banco: Banco | None = None,
) -> int:
    """Responde o que falta e grava uma linha por pergunta. Devolve quantas falharam.

    `banco` é onde o gabarito roda, quando o agente avaliado usa outro.
    """
    versao = hashlib.sha256(agente.sistema.encode()).hexdigest()[:12]
    motor = versao_do_motor(agente.banco.base)
    feitas = set()
    if saida.exists():
        feitas = {json.loads(x)["id"] for x in saida.read_text(encoding="utf-8").splitlines()}

    def fazer(pergunta: dict) -> dict | None:
        inicio = time.time()
        for espera in (*ESPERAS, None):
            try:
                execucao = agente.perguntar(pergunta["texto"])
                break
            except ModeloFalhou as erro:
                print(pergunta["id"], "modelo falhou:", erro, flush=True)
                if espera is None:
                    return None
                time.sleep(espera)
        esperado = gabarito(banco or agente.banco, pergunta)
        dados = execucao.como_dict()

        def nota(qual: str) -> bool:
            return nota_da(pergunta, esperado, dados[qual], sinonimos)

        return {
            "id": pergunta["id"],
            "nivel": pergunta["nivel"],
            "instrucoes": versao,
            "motor": motor,
            "relogio": [round(inicio), round(time.time())],
            "esperado": esperado,
            "certo_rascunho": nota("rascunho"),
            "certo": nota("final"),
            **dados,
        }

    falhas = 0
    pendentes = [p for p in perguntas if p["id"] not in feitas]
    saida.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(paralelo) as fila, saida.open("a", encoding="utf-8") as arquivo:
        for linha in fila.map(fazer, pendentes):
            if linha is None:
                falhas += 1
                continue
            arquivo.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")
            arquivo.flush()
            final = linha["final"]
            print(
                "ok  " if linha["certo"] else "ERRO",
                linha["id"],
                final["valores"][:6] or final["motivo"],
                f"| esperado {linha['esperado'][:6]}",
                f"| {len(linha['passos'])} passos {linha['segundos']:.0f} s",
                flush=True,
            )
    return falhas


def main() -> None:
    leitor = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    leitor.add_argument("--conjunto", choices=CONJUNTOS, required=True)
    leitor.add_argument("--modelo", required=True)
    # No teste, "metricas" sai do rascunho de "verificacao" e não precisa de rodada própria
    leitor.add_argument("--configuracao", choices=[*CONFIGURACOES, "arquivo"], required=True)
    leitor.add_argument("--rodada", type=int, default=1)
    leitor.add_argument("--paralelo", type=int, default=3)
    args = leitor.parse_args()

    banco = Banco(carregar())
    arquivo = ler_perguntas(banco.base)
    erros = conferir_perguntas(banco, arquivo)
    if erros:
        leitor.error("perguntas.toml: " + "; ".join(erros))
    if args.configuracao == "arquivo":
        agente = arquivo_original.montar(args.modelo, banco.base)
    else:
        agente = montar(args.modelo, banco, CamadaMetricas(banco), args.configuracao)
    saida = RESULTADOS / f"{args.conjunto}_{args.modelo}_{args.configuracao}_{args.rodada}.jsonl"
    perguntas = [p for p in arquivo["pergunta"] if p["conjunto"] == args.conjunto]
    sinonimos = arquivo.get("sinonimos", {})
    falhas = avaliar(agente, perguntas, sinonimos, saida, args.paralelo, banco)
    if falhas:
        leitor.exit(1, f"{falhas} perguntas sem resposta do modelo. Rode de novo para completar.\n")


if __name__ == "__main__":
    main()
