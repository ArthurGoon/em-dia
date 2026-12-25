"""Procura mudança de cadastro: total quase parado e categorias trocando muito de tamanho.

    python ferramentas/procurar_quebras.py

Para cada dimensão e cada mês, soma quanto da carteira trocou de categoria em relação ao mês
anterior (metade da soma das variações de participação). Mês muito acima do costume da própria
dimensão é suspeito, e a comparação de categorias que atravessa esse mês não vale.
"""

from __future__ import annotations

import statistics
from collections import defaultdict

from motor.banco import Banco
from motor.base import carregar

DIMENSOES = {
    "renda (PF)": ("c.porte", "c.cliente = 'PF'"),
    "ocupação (PF)": ("c.ocupacao", "c.cliente = 'PF'"),
    "porte (PJ)": ("c.porte", "c.cliente = 'PJ'"),
    "setor (PJ)": ("c.setor", "c.cliente = 'PJ'"),
    "segmento (PF)": ("f.segmento", "c.cliente = 'PF'"),
    "segmento (PJ)": ("f.segmento", "c.cliente = 'PJ'"),
    "modalidade (PF)": ("k.modalidade", "c.cliente = 'PF'"),
    "modalidade (PJ)": ("k.modalidade", "c.cliente = 'PJ'"),
    "submodalidade (PF)": ("k.submodalidade", "c.cliente = 'PF'"),
    "submodalidade (PJ)": ("k.submodalidade", "c.cliente = 'PJ'"),
    "origem": ("k.origem", "TRUE"),
    "indexador": ("k.indexador", "TRUE"),
    "estado (PF)": ("f.uf", "c.cliente = 'PF'"),
    "estado (PJ)": ("f.uf", "c.cliente = 'PJ'"),
}
VEZES = 4  # quantas vezes a troca mediana da dimensão
MINIMO = 0.75  # % da carteira que precisa ter trocado de categoria


def main() -> None:
    banco = Banco(carregar())
    meses = [x[0] for x in banco.consultar("SELECT ano_mes FROM dim_mes ORDER BY 1").linhas]
    for nome, (coluna, onde) in DIMENSOES.items():
        saldo: dict = defaultdict(dict)
        for ano in ("2023", "2024", "2025", "2026"):
            for trimestre in ("01-01", "04-01", "07-01", "10-01"):
                consulta = banco.consultar(
                    f"""SELECT strftime(f.data_base, '%Y-%m') AS mes, {coluna} AS categoria,
                    SUM(f.carteira_ativa) AS saldo
                    FROM fato_carteira AS f JOIN dim_cliente AS c USING (id_cliente)
                    JOIN dim_credito AS k USING (id_credito)
                    WHERE {onde} AND f.data_base >= DATE '{ano}-{trimestre}'
                    AND f.data_base < DATE '{ano}-{trimestre}' + INTERVAL 3 MONTH
                    GROUP BY f.data_base, {coluna}"""
                )
                assert not consulta.cortado
                for mes, categoria, valor in consulta.linhas:
                    saldo[mes][categoria] = valor
        trocas = {}
        for antes, depois in zip(meses, meses[1:], strict=False):
            a, d = saldo[antes], saldo[depois]
            ta, td = sum(a.values()), sum(d.values())
            muda = {c: 100 * (d.get(c, 0) / td - a.get(c, 0) / ta) for c in a.keys() | d.keys()}
            trocas[depois] = (sum(map(abs, muda.values())) / 2, 100 * (td / ta - 1), muda, a, d)
        comum = statistics.median(t[0] for t in trocas.values())
        print(f"\n{nome}: troca mediana de {comum:.2f}% da carteira por mês")
        for mes, (troca, total, muda, a, d) in trocas.items():
            if troca < max(VEZES * comum, MINIMO):
                continue
            print(f"  {mes}: {troca:.2f}% trocou de categoria, total {total:+.1f}%")
            for c in sorted(muda, key=lambda c: -abs(muda[c]))[:4]:
                print(f"      {c[:70]}: {a.get(c, 0) / 1e9:.1f} para {d.get(c, 0) / 1e9:.1f} bi")


if __name__ == "__main__":
    main()
