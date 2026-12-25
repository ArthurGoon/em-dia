from dataclasses import replace

import pytest
from conftest import ACEITAS, VENDAS_2023, VENDAS_2024

from motor.pipeline import QualidadeReprovada, conferir, construir


def test_cada_registro_e_aceito_ou_tem_um_motivo(banco):
    con = banco._con.cursor()
    motivos = dict(con.execute("SELECT * FROM qualidade.descarte").fetchall())
    assert motivos == {"aceita": ACEITAS, "sem valor": 2, "fora de 2023 e 2024": 1}
    assert sum(motivos.values()) == sum(n for n, _ in VENDAS_2023 + VENDAS_2024)


def test_tabela_de_passagem_nao_chega_a_base(base, banco):
    con = banco._con.cursor()
    esquemas = {e for (e,) in con.execute("SELECT DISTINCT table_schema FROM "
                "information_schema.tables").fetchall()}  # fmt: skip
    assert "etapa" not in esquemas
    assert [a.name for a in base.arquivo.parent.iterdir()] == ["teste.duckdb"]


def test_regra_quebrada_nao_publica(base, pasta_bruta, tmp_path, monkeypatch):
    destino = tmp_path / "teste.duckdb"
    destino.write_text("base anterior")

    def reprovar(con):
        con.execute("UPDATE qualidade.testes SET falhas = 3 WHERE regra LIKE 'toda data%'")
        conferir(con)

    monkeypatch.setattr("motor.pipeline.conferir", reprovar)
    with pytest.raises(QualidadeReprovada, match="toda data existe em dim_tempo: 3"):
        construir(replace(base, arquivo=destino), pasta_bruta, memoria="500MB")
    assert destino.read_text() == "base anterior"
    assert [a.name for a in tmp_path.iterdir()] == ["teste.duckdb"]


def test_sem_arquivo_bruto_diz_qual_falta(base, tmp_path):
    with pytest.raises(FileNotFoundError, match="vendas_"):
        construir(replace(base, arquivo=tmp_path / "x.duckdb"), tmp_path)
