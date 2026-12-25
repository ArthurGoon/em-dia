"""Gera o arquivo da frase da primeira tela: modalidade x lugar x pessoa ou empresa x mês.

    python ferramentas/dados_da_frase.py

Cada combinação guarda a carteira em R$ milhões e a taxa em centésimos de ponto percentual
(875 é 8,75%). A taxa é sempre soma dividida por soma, dentro de um único mês. Combinação com
menos de R$ 100 milhões de carteira sai como nula: ali, uma dívida grande muda a taxa inteira.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import duckdb

RAIZ = Path(__file__).parents[1]
DESTINO = RAIZ / "docs" / "dados" / "frase.json"
MINIMO = 100_000_000
# nome na base -> nome na frase ("De cada R$ 100 em ...")
MODALIDADES = {
    "": "todo o crédito",
    "Financiamentos rurais": "crédito rural",
    "Empréstimos": "empréstimos",
    "Financiamentos imobiliários": "crédito imobiliário",
    "Financiamentos": "financiamentos",
    "Financiamentos à exportação": "crédito para exportação",
    "Direitos creditórios descontados": "desconto de duplicatas",
    "Operações de arrendamento": "arrendamento",
}
CONSULTA = """
SELECT
    COALESCE(k.modalidade, '') AS modalidade,
    COALESCE(f.uf, '') AS uf,
    COALESCE(c.cliente, '') AS cliente,
    m.ano_mes,
    SUM(f.carteira_ativa) AS ativa,
    SUM(f.carteira_inadimplida) AS inadimplida
FROM fato_carteira AS f
JOIN dim_mes AS m USING (data_base)
JOIN dim_cliente AS c USING (id_cliente)
JOIN dim_credito AS k USING (id_credito)
GROUP BY GROUPING SETS (
    (m.ano_mes),
    (m.ano_mes, c.cliente),
    (m.ano_mes, f.uf),
    (m.ano_mes, k.modalidade),
    (m.ano_mes, f.uf, c.cliente),
    (m.ano_mes, k.modalidade, c.cliente),
    (m.ano_mes, k.modalidade, f.uf),
    (m.ano_mes, k.modalidade, f.uf, c.cliente)
)
"""


def main() -> None:
    con = duckdb.connect(
        str(RAIZ / "dados" / "base.duckdb"),
        read_only=True,
        config={"memory_limit": "1200MB", "threads": 2},
    )
    meses = [m for (m,) in con.execute("SELECT ano_mes FROM dim_mes ORDER BY 1").fetchall()]
    nomes = dict(con.execute("SELECT uf, estado FROM dim_uf ORDER BY estado").fetchall())
    ordem = {m: i for i, m in enumerate(meses)}
    series: dict[str, list] = {}
    escondidas = total = 0
    for modalidade, uf, cliente, mes, ativa, inadimplida in con.execute(CONSULTA).fetchall():
        if modalidade not in MODALIDADES:
            continue
        chave = f"{list(MODALIDADES).index(modalidade)}|{uf}|{cliente}"
        carteira, taxa = series.setdefault(chave, [[0] * len(meses), [None] * len(meses)])
        total += 1
        if ativa < MINIMO:
            escondidas += 1
            continue
        carteira[ordem[mes]] = round(ativa / 1e6)
        taxa[ordem[mes]] = round(10000 * inadimplida / ativa)
    series = {k: v for k, v in sorted(series.items()) if any(v[0])}
    dados = {
        "meses": meses,
        "modalidades": [list(par) for par in MODALIDADES.items()],
        "estados": nomes,
        "minimo_milhoes": MINIMO // 1_000_000,
        "series": series,
    }
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + "\n"
    DESTINO.write_text(texto, encoding="utf-8")
    print(f"{len(series)} séries, {escondidas} de {total} pontos escondidos por carteira pequena")
    print(
        f"{len(texto) / 1024:.0f} KB, {len(gzip.compress(texto.encode())) / 1024:.0f} KB com gzip"
    )


if __name__ == "__main__":
    main()
