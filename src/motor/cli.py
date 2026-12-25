"""Pergunte pelo terminal: motor "Quantas vendas houve em 2024?" """

from __future__ import annotations

import argparse
import os

from motor.banco import Banco
from motor.base import carregar
from motor.metricas import CamadaMetricas
from motor.montagem import CONFIGURACOES, montar

MODELO_PADRAO = os.environ.get("MOTOR_MODELO", "claude-haiku-5-5")


def main() -> None:
    leitor = argparse.ArgumentParser(description=__doc__)
    leitor.add_argument("pergunta")
    leitor.add_argument("--modelo", default=MODELO_PADRAO, help="nome, ou api:nome")
    leitor.add_argument("--configuracao", default="metricas", choices=CONFIGURACOES)
    args = leitor.parse_args()

    banco = Banco(carregar())
    agente = montar(args.modelo, banco, CamadaMetricas(banco), args.configuracao)
    execucao = agente.perguntar(args.pergunta)
    for numero, passo in enumerate(execucao.passos, 1):
        print(f"\n[{numero}] {passo.acao}")
        if passo.sql:
            print(passo.sql)
        if passo.resultado:
            print(passo.resultado)
    print(f"\n{execucao.final.tipo.upper()}: {execucao.final.texto}")
    if execucao.final.valores:
        print("Valores:", execucao.final.valores)
    print(f"US$ {execucao.custo_usd:.4f} | {execucao.segundos:.1f} s | {execucao.modelo}")


if __name__ == "__main__":
    main()
