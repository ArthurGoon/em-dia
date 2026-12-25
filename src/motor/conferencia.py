"""Confere a descrição da base contra o banco pronto. Rode depois de trocar a base.

python -m motor.conferencia
"""

from __future__ import annotations

import sys

from motor.banco import Banco, ConsultaFalhou
from motor.base import carregar
from motor.metricas import CamadaMetricas, Pedido
from motor.seguranca import SQLRecusado


def conferir_base(banco: Banco) -> list[str]:
    """Devolve os problemas: coluna sem descrição, descrição sem coluna, métrica que não roda."""
    base = banco.base
    problemas = []
    existem: dict[str, set[str]] = {}
    for tabela, coluna in banco.colunas():
        existem.setdefault(tabela, set()).add(coluna)
    for tabela in sorted(existem.keys() | base.esquema.keys()):
        no_banco, descritas = existem.get(tabela, set()), base.colunas(tabela)
        problemas += [f"{tabela}.{c} não está em esquema.toml" for c in no_banco - descritas]
        problemas += [f"{tabela}.{c} não existe no banco" for c in descritas - no_banco]
        citadas = set(base.esquema.get(tabela, {}).get("_sem_lista", ()))
        for coluna, outras in base.esquema.get(tabela, {}).get("_acompanha", {}).items():
            citadas |= {coluna, *outras}
        problemas += [f"{tabela}.{c} citada e não descrita" for c in citadas - descritas]
    if problemas:
        return sorted(problemas)

    camada = CamadaMetricas(banco)
    for metrica in base.metricas.values():
        cortes = [n for n in base.dimensoes if base.serve(n, metrica.fato)]
        for agrupar in [[], *([n] for n in cortes)]:
            try:
                camada.consultar(Pedido(metrica.chave, agrupar, ordem="maior"))
            except (SQLRecusado, ConsultaFalhou) as erro:
                problemas.append(f"{metrica.chave} por {agrupar or 'total'}: {erro}")
    return problemas


def main() -> None:
    problemas = conferir_base(Banco(carregar()))
    print("\n".join(problemas) or "Base conferida: dicionário, métricas e dimensões batem.")
    sys.exit(bool(problemas))


if __name__ == "__main__":
    main()
