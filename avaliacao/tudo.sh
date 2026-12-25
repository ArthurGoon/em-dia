#!/bin/sh
# Avaliação completa. Pode parar e recomeçar: o que já foi respondido não se repete.
#   MODELOS="pequeno maior" sh avaliacao/tudo.sh
set -e
cd "$(dirname "$0")/.."
for modelo in ${MODELOS:-claude-haiku-5-5 claude-sonnet-5-6}; do
    for configuracao in esquema glossario verificacao; do
        python avaliacao/rodar.py --conjunto teste --modelo "$modelo" --configuracao "$configuracao" --paralelo "${PARALELO:-3}"
    done
done
python avaliacao/resumir.py
