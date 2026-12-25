"""Caminhos e limites, num lugar só."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PASTA_BASE = Path(os.environ.get("MOTOR_BASE", RAIZ / "base"))

LIMITE_LINHAS = 200  # linhas que uma consulta pode devolver
LIMITE_SEGUNDOS = 10.0  # tempo máximo de uma consulta
LIMITE_PASSOS = 8  # chamadas ao modelo em uma pergunta
