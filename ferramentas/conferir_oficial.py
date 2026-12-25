"""Compara a base com as séries que o Banco Central publica nas Estatísticas de crédito.

    python ferramentas/conferir_oficial.py

`base/oficial_sgs.csv` guarda as séries 20539, 20540 e 20541 (saldo, em R$ milhões) e 21082,
21083 e 21084 (inadimplência, em %), copiadas do SGS. As duas fontes são do Banco Central e têm
escopo um pouco diferente, então o esperado é ficar perto e andar junto, e não ser igual.
"""

from __future__ import annotations

import csv
from pathlib import Path

from motor.banco import Banco
from motor.base import carregar

OFICIAL = Path(__file__).parent.parent / "base" / "oficial_sgs.csv"
SQL = """
SELECT strftime(f.data_base, '%Y-%m') AS mes,
    SUM(f.carteira_ativa) / 1e6 AS saldo_total,
    SUM(f.carteira_ativa) FILTER (WHERE c.cliente = 'PJ') / 1e6 AS saldo_pj,
    SUM(f.carteira_ativa) FILTER (WHERE c.cliente = 'PF') / 1e6 AS saldo_pf,
    100 * SUM(f.carteira_inadimplida) / SUM(f.carteira_ativa) AS inadimplencia_total,
    100 * SUM(f.carteira_inadimplida) FILTER (WHERE c.cliente = 'PJ')
        / SUM(f.carteira_ativa) FILTER (WHERE c.cliente = 'PJ') AS inadimplencia_pj,
    100 * SUM(f.carteira_inadimplida) FILTER (WHERE c.cliente = 'PF')
        / SUM(f.carteira_ativa) FILTER (WHERE c.cliente = 'PF') AS inadimplencia_pf
FROM fato_carteira AS f JOIN dim_cliente AS c USING (id_cliente)
GROUP BY mes ORDER BY mes
"""


def correlacao(a: list[float], b: list[float]) -> float:
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    cima = sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True))
    baixo = sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)
    return cima / baixo**0.5


def main() -> None:
    with OFICIAL.open(encoding="utf-8") as arquivo:
        oficial = {x["ano_mes"]: x for x in csv.DictReader(arquivo)}
    consulta = Banco(carregar()).consultar(SQL)
    nossos = {x[0]: dict(zip(consulta.colunas, x, strict=True)) for x in consulta.linhas}
    meses = sorted(oficial.keys() & nossos.keys())
    print(f"{len(meses)} meses, de {meses[0]} a {meses[-1]}")
    for medida in consulta.colunas[1:]:
        a = [nossos[m][medida] for m in meses]
        b = [float(oficial[m][medida]) for m in meses]
        saldo = medida.startswith("saldo")
        difs = [100 * (x / y - 1) if saldo else x - y for x, y in zip(a, b, strict=True)]
        print(
            f"{medida:20} diferença de {min(difs):+.2f} a {max(difs):+.2f} "
            f"{'%' if saldo else 'ponto'}, última {difs[-1]:+.2f}, "
            f"correlação {correlacao(a, b):.4f}"
        )


if __name__ == "__main__":
    main()
