import pytest

from motor.metricas import Pedido, PedidoInvalido


def valor(camada, *args, **kwargs):
    pedido = Pedido(*args, **kwargs)
    _, resultado = camada.consultar(pedido)
    assert len(resultado.linhas) == 1
    return resultado.linhas[0][resultado.colunas.index(pedido.metrica)]


def test_taxa_usa_so_quem_tem_registro(camada):
    # São Paulo em 2024: 10 atrasadas, 21 no prazo e 4 sem registro, que ficam fora
    taxa = valor(camada, "atraso", filtros={"uf": "SP", "ano": 2024})
    assert taxa == pytest.approx(100 * 10 / 31)


def test_dinheiro_em_decimal_sai_como_numero(camada):
    total = valor(camada, "receita", filtros={"canal": "site"})
    assert (type(total), total) == (float, 302.5)


def test_grupo_com_muito_registro_em_branco_nao_entra_na_comparacao(camada):
    _, r = camada.consultar(Pedido("atraso", ["uf"], ordem="maior"))
    assert [linha[0] for linha in r.linhas] == ["SP"]  # o Paraná tem 33% preenchidos
    _, r = camada.consultar(Pedido("atraso", filtros={"uf": "PR"}))
    assert r.linhas[0] == pytest.approx((90, 10, 100 / 3))  # sozinho aparece, com o aviso ao lado


def test_minimo_de_casos_vale_para_taxa_e_mediana_e_nao_para_contagem(camada):
    def lojas(metrica, **kwargs):
        _, r = camada.consultar(Pedido(metrica, ["loja"], **kwargs))
        return {linha[:2] for linha in r.linhas}

    assert ("Praia", "BA") not in lojas("ticket")
    assert ("Praia", "BA") in lojas("ticket", minimo=1)
    assert ("Praia", "BA") in lojas("vendas")


def test_grupo_sem_informacao_so_aparece_se_for_pedido(camada):
    _, r = camada.consultar(Pedido("vendas", ["canal"]))
    assert "não informado" not in [linha[0] for linha in r.linhas]
    assert valor(camada, "vendas", filtros={"canal": "não informado"}) == 1


def test_zero_ausente_nao_apaga_o_falso(base):
    assert base.sem_informacao(0)
    assert not base.sem_informacao(False)


def test_nome_repetido_pede_o_acompanhante(camada):
    with pytest.raises(PedidoInvalido, match="Centro existe em PR, SP. Filtre também por uf"):
        camada.escrever_sql(Pedido("vendas", filtros={"loja": "centro"}))
    assert valor(camada, "vendas", filtros={"loja": "Centro", "uf": "PR"}) == 30
    assert valor(camada, "vendas", filtros={"loja": "Praia"}) == 3


def test_ordem_natural_vem_da_coluna_de_ordem(camada):
    _, r = camada.consultar(Pedido("vendas", ["mes"]))
    assert [linha[0] for linha in r.linhas] == ["março", "dezembro"]


@pytest.mark.parametrize(
    ("de", "ate", "esperado"),
    [
        ("2023", "2023", 12),
        ("2024-03", "2024-03", 68),
        ("2024-03-06", None, 0),
        (None, "2023-12-31", 12),
        (None, "2023-12-30", 0),
    ],
)
def test_periodo(camada, de, ate, esperado):
    assert valor(camada, "vendas", de=de, ate=ate) == esperado


def test_ultimo_dia_entra_mesmo_quando_a_coluna_tem_hora(camada):
    assert valor(camada, "atendimentos", ate="2024-03-31") == 5
    assert valor(camada, "atendimentos", ate="2024-03-30") == 0


def test_dimensao_de_outro_fato_e_recusada_com_as_que_servem(camada):
    assert valor(camada, "atendimentos", filtros={"uf": "SP"}) == 5
    with pytest.raises(PedidoInvalido, match="'canal' não vale para atendimentos.*uf, loja"):
        camada.escrever_sql(Pedido("atendimentos", ["canal"]))
    assert "canal: balcão, não informado, site (não vale para atendimentos)" in camada.catalogo()


@pytest.mark.parametrize(
    "pedido",
    [
        Pedido("lucro"),
        Pedido("vendas", ["cidade"]),
        Pedido("vendas", filtros={"uf": "ZZ"}),
        Pedido("vendas", filtros={"uf": []}),
        Pedido("vendas", filtros={"uf": "SP' OR '1'='1"}),
        Pedido("vendas", de="2024-13"),
        Pedido("vendas", ate="2024-13"),
        Pedido("vendas", ate="2024-02-30"),
        Pedido("vendas", ate="9999"),
        Pedido("vendas", de="ontem"),
        Pedido("vendas", ["uf"], ordem="uf; DROP TABLE x"),
    ],
)
def test_pedido_invalido_explica(camada, pedido):
    with pytest.raises(PedidoInvalido):
        camada.escrever_sql(pedido)
