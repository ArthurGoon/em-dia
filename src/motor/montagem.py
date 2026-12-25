"""Monta o agente em cada configuração usada no produto e na avaliação."""

from __future__ import annotations

from motor import esquema
from motor.agente import Agente
from motor.banco import Banco
from motor.metricas import CamadaMetricas
from motor.modelos import Modelo, criar
from motor.verificacao import Verificador

CONFIGURACOES = ("esquema", "glossario", "metricas", "verificacao")


def montar(
    modelo: Modelo | str, banco: Banco, camada: CamadaMetricas, configuracao: str = "metricas"
) -> Agente:
    if configuracao not in CONFIGURACOES:
        raise ValueError(f"configuração deve ser uma de {CONFIGURACOES}")
    modelo = criar(modelo) if isinstance(modelo, str) else modelo
    if configuracao == "esquema":
        return Agente(modelo, banco)
    if configuracao == "glossario":
        return Agente(modelo, banco, glossario=camada.definicoes())
    verificador = None
    if configuracao == "verificacao":
        verificador = Verificador(
            banco.base, esquema.descrever(banco.base) + "\n" + camada.catalogo(), modelo
        )
    return Agente(modelo, banco, metricas=camada, verificador=verificador)
