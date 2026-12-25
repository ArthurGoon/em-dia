BRUTO ?= dados/brutos

.PHONY: instalar dados conferir teste api avaliacao

instalar:
	python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

dados:            ## monta a base a partir dos arquivos em $(BRUTO) e confere a descrição
	.venv/bin/motor-pipeline "$(BRUTO)"
	.venv/bin/motor-conferir

conferir:
	.venv/bin/motor-conferir

teste:
	.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest -q

api:
	.venv/bin/uvicorn --factory motor.api:criar_app

avaliacao:        ## chama o modelo: seis rodadas do conjunto de teste
	PATH="$(CURDIR)/.venv/bin:$$PATH" sh avaliacao/tudo.sh
