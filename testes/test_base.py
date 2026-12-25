import shutil

import pytest
from conftest import PASTA

from motor.banco import Banco
from motor.base import BaseMalDescrita, carregar
from motor.conferencia import conferir_base


@pytest.fixture
def copia(tmp_path):
    """Pasta de configuração que o teste pode estragar."""
    shutil.copytree(PASTA, tmp_path / "base")

    def mudar(arquivo, antes, depois):
        caminho = tmp_path / "base" / arquivo
        texto = caminho.read_text(encoding="utf-8")
        assert antes in texto
        caminho.write_text(texto.replace(antes, depois), encoding="utf-8")
        return tmp_path / "base"

    return mudar


def test_base_bem_descrita_nao_tem_problema(banco):
    assert conferir_base(banco) == []


@pytest.mark.parametrize(
    ("arquivo", "antes", "depois", "aviso"),
    [
        ("base.toml", 'data = "momento"', 'data = "quando"', "fato_atendimento.quando"),
        ("base.toml", "assunto =", "tema =", "assunto"),
        ("metricas.toml", 'fato = "fato_atendimento"', 'fato = "fato_x"', "fato_x"),
        ("metricas.toml", "casos_minimos", "minimo", "minimo"),
        ("dimensoes.toml", '"l.uf"', '"z.uf"', "junção desconhecida z"),
        ("dimensoes.toml", '"l.uf"', '"l.estado"', "l.estado"),
        ("dimensoes.toml", '"f.canal"', '"f.cor"', "canal não se liga"),
        ("dimensoes.toml", 'acompanha = "uf"', 'acompanha = "ano"', "mesma junção"),
        ("dimensoes.toml", 'chave = "id_loja"', 'chave = "codigo"', "dim_loja.codigo"),
        ("esquema.toml", "[dim_loja]", "[dim_loja", "esquema.toml"),
    ],
)
def test_configuracao_errada_diz_onde(copia, arquivo, antes, depois, aviso):
    with pytest.raises(BaseMalDescrita, match=aviso):
        carregar(copia(arquivo, antes, depois))


def test_falta_de_arquivo_diz_qual(tmp_path):
    with pytest.raises(BaseMalDescrita, match="base.toml"):
        carregar(tmp_path)


@pytest.mark.parametrize(
    ("arquivo", "antes", "depois", "problema"),
    [
        ("esquema.toml", 'canal = "balcão', 'cor = "balcão', None),
        ("esquema.toml", 'nome_mes = "janeiro a dezembro."', "", None),
        ("esquema.toml", '"data_venda", "valor"', '"preco"', "fato_venda.preco citada"),
        ("metricas.toml", "SUM(f.valor)", "SUM(f.preco)", "receita por total"),
        ("metricas.toml", "SUM(f.valor)", "f.valor", "receita por total"),
    ],
)
def test_conferencia_acha_o_que_nao_bate_com_o_banco(
    copia, base, monkeypatch, arquivo, antes, depois, problema
):
    monkeypatch.setenv("MOTOR_ARQUIVO", str(base.arquivo))
    pasta = copia(arquivo, antes, depois)
    if problema is None:  # a própria leitura já percebe, porque uma dimensão usa a coluna
        with pytest.raises(BaseMalDescrita):
            carregar(pasta)
        return
    estragada = Banco(carregar(pasta))
    assert any(p.startswith(problema) for p in conferir_base(estragada))
    estragada.fechar()


def test_coluna_sem_descricao_e_apontada(copia, base, monkeypatch):
    monkeypatch.setenv("MOTOR_ARQUIVO", str(base.arquivo))
    banco = Banco(carregar(copia("esquema.toml", 'valor = "Valor da venda, em reais."', "")))
    assert "fato_venda.valor não está em esquema.toml" in conferir_base(banco)
    banco.fechar()
