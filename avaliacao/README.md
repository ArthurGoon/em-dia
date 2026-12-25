# A avaliação

[Voltar ao projeto](../README.md)

## Resultado

Pedir ao modelo que revise a própria resposta parecia prudente. Medido nas 40 perguntas, com três modelos, não consertou nem estragou nenhuma, e encareceu cada pergunta de 54% a 103%. Ficou desligada. Quem quiser liga com `--configuracao verificacao`.

| 40 perguntas de teste | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---:|---:|---:|
| Só com o esquema das tabelas | 38 | 39 | 39 |
| Com as definições em texto | 38 | 40 | 40 |
| **Com a camada de métricas (padrão)** | **39** | **40** | **40** |
| Com métricas e segunda checagem | 39 | 40 | 40 |
| Custo por mil, no padrão | US$ 0,61 | US$ 7,47 | US$ 11,25 |
| Custo por mil, com a checagem | US$ 1,24 | US$ 11,49 | US$ 19,40 |

- **O que o teste separa.** Quase nada: 39 certas em 40 querem dizer algo entre 87% e 100%, e nenhuma troca de configuração ou de modelo passa de duas perguntas (teste pareado, p de 0,5 ou mais).
- **O erro que mais importa** é o que sai sem aviso. Só com o esquema, os três modelos calculam certo a alta do ativo problemático em janeiro de 2025 e não dizem que a definição mudou naquele mês. No padrão, nenhuma resposta errada saiu como certa: o erro do Haiku foi recusar uma pergunta que tinha resposta.

## Como a nota é dada

São 80 perguntas que uma gerência de crédito faria: 40 para ajustar e 40 para medir. As 66 respostas que são número ou nome foram refeitas em Python puro, direto dos arquivos originais, e as duas contas batem.

- **O que vale:** o valor respondido, comparado por código com o gabarito. Os outros números do texto não são conferidos, e qualquer recusa em pergunta sem resposta conta como certa.
- **Mudou depois de ver as respostas,** e foi reaplicado a todos os modelos: a regra que reconhece o aviso obrigatório; aceitar dezembro ou os doze meses em pergunta sobre "o ano", se o texto diz qual usou; e o erro aceito em diferenças pequenas, de 0,06 para 0,006 ponto. Isso somou uma resposta certa a 4 das 12 notas da tabela: Haiku e Opus só com o esquema, e Sonnet com definições e com métricas.
- **Limites:** cada pergunta rodou uma vez. Sem as 11 parecidas, os acertos ficam entre 28 e 29 de 29.
- **Custo:** valor informado pela ferramenta de linha de comando em 25/12/2026, compatível com a [tabela de preços](https://platform.claude.com/docs/en/about-claude/pricing) do mesmo dia. Inclui o desconto do texto repetido entre perguntas seguidas. Sem ele, mil perguntas no padrão custariam US$ 1,46, US$ 23,39 e US$ 43,07.

Resposta por resposta: [`resultados`](resultados).

## Os dados contra a fonte

- **18 regras de qualidade** travam a montagem da base. Uma linha entre 14.339.330 não fecha no arquivo oficial, por R$ 3.088,53, e ficou como veio.
- **Contra as [séries do Banco Central](https://www3.bcb.gov.br/sgspub/)**, a inadimplência total difere de -0,26 a +0,11 ponto. O saldo fica de 2,5% a 4,5% acima: o SCR.data soma operação por operação, e a série usa totais enviados pelos bancos.
