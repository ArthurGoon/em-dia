"""API HTTP. Suba com: uvicorn --factory motor.api:criar_app"""

from __future__ import annotations

import os
import threading
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from motor.agente import TAMANHO_MAXIMO_PERGUNTA
from motor.banco import Banco, ConsultaFalhou, Resultado
from motor.base import carregar
from motor.metricas import CamadaMetricas, Pedido, PedidoInvalido
from motor.modelos import Modelo, ModeloFalhou, criar
from motor.montagem import montar
from motor.seguranca import SQLRecusado

PERGUNTAS_AO_MESMO_TEMPO = 2
Data = Annotated[str, Field(pattern=r"^\d{4}(-\d{2}){0,2}$")]


class PedidoPergunta(BaseModel):
    pergunta: str = Field(min_length=3, max_length=TAMANHO_MAXIMO_PERGUNTA)
    configuracao: Literal["metricas", "verificacao"] = "metricas"


class PedidoSQL(BaseModel):
    sql: str = Field(min_length=6, max_length=5000)


class PedidoMetrica(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrica: str
    agrupar_por: list[str] = Field(default=[], max_length=4)
    filtros: dict[str, str | int | list[str | int]] = {}
    de: Data | None = None
    ate: Data | None = None
    ordem: Literal["natural", "maior", "menor"] = "natural"
    limite: int = Field(default=50, ge=1, le=200)
    minimo: int | None = Field(default=None, ge=0)


def criar_app(banco: Banco | None = None, modelo: Modelo | None = None) -> FastAPI:
    banco = banco or Banco(carregar())
    camada = CamadaMetricas(banco)
    modelo = modelo or criar(os.environ.get("MOTOR_MODELO", "claude-haiku-5-5"))
    vagas = threading.BoundedSemaphore(PERGUNTAS_AO_MESMO_TEMPO)
    app = FastAPI(
        title=banco.base.nome,
        description=banco.base.descricao,
        version="1.0.0",
    )

    @app.get("/saude")
    def saude() -> dict:
        registros = {
            fato: banco.consultar(f"SELECT COUNT(*) FROM {fato}").linhas[0][0]
            for fato in banco.base.fatos
        }
        return {"situacao": "ok", "registros": registros, "modelo": modelo.nome}

    @app.get("/esquema")
    def ver_esquema() -> dict:
        return banco.base.esquema

    @app.get("/metricas")
    def ver_metricas() -> dict:
        return {
            "regra": camada.texto_da_regra(),
            "metricas": {
                chave: {"nome": m.nome, "unidade": m.unidade, "descricao": m.descricao}
                for chave, m in camada.metricas.items()
            },
        }

    @app.post("/metricas/consulta")
    def consultar_metrica(pedido: PedidoMetrica) -> dict:
        try:
            sql, resultado = camada.consultar(Pedido(**pedido.model_dump()))
        except (PedidoInvalido, ConsultaFalhou) as erro:
            raise HTTPException(422, str(erro)) from erro
        return {"sql": sql} | _tabela(resultado)

    @app.post("/sql")
    def rodar_sql(pedido: PedidoSQL) -> dict:
        try:
            return _tabela(banco.consultar(pedido.sql))
        except (SQLRecusado, ConsultaFalhou) as erro:
            raise HTTPException(422, str(erro)) from erro

    @app.post("/perguntar")
    def perguntar(pedido: PedidoPergunta) -> dict:
        if not vagas.acquire(blocking=False):
            raise HTTPException(429, "Muitas perguntas ao mesmo tempo. Tente de novo em instantes.")
        try:
            agente = montar(modelo, banco, camada, pedido.configuracao)
            execucao = agente.perguntar(pedido.pergunta)
        except ModeloFalhou as erro:
            raise HTTPException(503, "O modelo não respondeu.") from erro
        finally:
            vagas.release()
        final = execucao.final
        return {
            "tipo": final.tipo,
            "texto": final.texto,
            "valores": final.valores,
            "sql": execucao.sql,
            "passos": [
                {"acao": p.acao, "sql": p.sql, "resultado": p.resultado, "erro": p.erro}
                for p in execucao.passos
            ],
            "custo_usd": round(execucao.custo_usd, 6),
            "segundos": round(execucao.segundos, 2),
        }

    return app


def _tabela(resultado: Resultado) -> dict:
    return {
        "colunas": resultado.colunas,
        "linhas": resultado.linhas,
        "cortado": resultado.cortado,
        "segundos": round(resultado.segundos, 3),
    }
