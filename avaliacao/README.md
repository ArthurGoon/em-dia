# A avaliação

[Voltar ao projeto](../README.md)

## A prova com pegadinha

A pergunta era direta: o modelo já não acertaria sozinho? Em pergunta comum, quase sempre. Só com o arquivo original, o mais barato acertou 36 das 40. Por isso há uma segunda prova, com 30 perguntas nos pontos em que esta base engana.

| 30 perguntas com pegadinha | Certas | Conta certa, sem o aviso | Erradas ou recusadas | US$ por mil |
|---|---:|---:|---:|---:|
| Haiku 5.5, só com o arquivo | 17 | 6 | 7 | 2,58 |
| Opus 5.6, só com o arquivo | 23 | 7 | 0 | 40,69 |
| **Haiku 5.5, com a base pronta** | **29** | **0** | **1** | **0,89** |

- **As condições.** Só com o arquivo, o agente recebe a tabela como o Banco Central publica, com as mesmas regras de resposta, mais tempo e mais passos. Não recebe o manual do Banco Central, só os nomes e os tipos das colunas. Com a base pronta, recebe também a limpeza, a explicação das colunas, as definições e os avisos.
- **Repetição.** O modelo barato fez a prova três vezes. Só com o arquivo, acertou 17, 16 e 16. Com a base pronta, 29, 30 e 28. A tabela traz a primeira. O modelo caro fez uma vez.
- **As perguntas.** Foram escritas de propósito onde a base engana: taxa ou valor, código -1, saldo que não se soma, grupo que mudou, definição que mudou e coluna parecida. Ficaram prontas, com a resposta calculada na base e no arquivo original, antes de qualquer modelo ver as perguntas. Não medem o acerto em pergunta comum.
- **O modelo caro sabe fazer a conta.** Sem a base, ele acertou os 30 números. Faltou o aviso em 7 das 8 perguntas que dependiam dele, e cada pergunta custou 46 vezes mais que a do modelo barato com a base.

Para repetir: `python avaliacao/arquivo_original.py dados/brutos`, depois `avaliacao/rodar.py --conjunto dificil` com `--configuracao arquivo` e com `--configuracao metricas`.

## As 40 perguntas comuns

Pedir ao modelo que revise a própria resposta parecia prudente. Medido nas 40 perguntas, com três modelos, não consertou nem estragou nenhuma, e encareceu cada pergunta de 54% a 103%. Ficou desligada. Quem quiser liga com `--configuracao verificacao`.

| 40 perguntas de teste | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---:|---:|---:|
| Só com o arquivo original | 36 | não medido | não medido |
| Base limpa, com as colunas explicadas | 38 | 39 | 39 |
| E as definições em texto | 38 | 40 | 40 |
| **E as contas prontas (padrão)** | **39** | **40** | **40** |
| E uma segunda checagem | 39 | 40 | 40 |
| Custo por mil, no padrão | US$ 0,61 | US$ 7,47 | US$ 11,25 |
| Custo por mil, com a checagem | US$ 1,24 | US$ 11,49 | US$ 19,40 |

- **O que o teste separa.** Quase nada: 39 certas em 40 querem dizer algo entre 87% e 100%, e, com a base pronta, nenhuma troca de configuração ou de modelo passa de duas perguntas (teste pareado, p de 0,5 ou mais). Do arquivo original ao padrão são três, e isso também cabe no acaso. Por isso existe a prova com pegadinha.
- **O erro que mais importa** é o que sai sem aviso. Sem as definições, os três modelos calculam certo a alta do ativo problemático em janeiro de 2025 e não dizem que a definição mudou naquele mês. No padrão, nenhuma resposta errada saiu como certa: o erro do Haiku foi recusar uma pergunta que tinha resposta.

## Como a nota é dada

São 80 perguntas comuns que uma gerência de crédito faria, 40 para ajustar e 40 para medir, mais as 30 com pegadinha. As 96 respostas que são número ou nome foram refeitas em Python puro, direto dos arquivos originais, e as duas contas batem.

- **O que vale:** o valor respondido, comparado por código com o gabarito. Os outros números do texto não são conferidos, e qualquer recusa em pergunta sem resposta conta como certa.
- **Mudou depois de ver as respostas,** e foi reaplicado a todos os modelos: a regra que reconhece o aviso obrigatório; aceitar dezembro ou os doze meses em pergunta sobre "o ano", se o texto diz qual usou; e o erro aceito em diferenças pequenas, de 0,06 para 0,006 ponto. Isso somou uma resposta certa a 4 das 12 notas com a base limpa: Haiku e Opus sem as definições, e Sonnet com definições e com métricas.
- **Limites:** cada pergunta comum rodou uma vez. Sem as 11 parecidas, os acertos ficam entre 28 e 29 de 29.
- **Custo:** valor informado pela ferramenta de linha de comando em 25/12/2026, compatível com a [tabela de preços](https://platform.claude.com/docs/en/about-claude/pricing) do mesmo dia. Inclui o desconto do texto repetido entre perguntas seguidas. Sem ele, mil perguntas no padrão custariam US$ 1,46, US$ 23,39 e US$ 43,07.

Resposta por resposta: [`resultados`](resultados).

## Os dados contra a fonte

- **18 regras de qualidade** travam a montagem da base. Uma linha entre 14.339.330 não fecha no arquivo oficial, por R$ 3.088,53, e ficou como veio.
- **Contra as [séries do Banco Central](https://www3.bcb.gov.br/sgspub/)**, a inadimplência total difere de -0,26 a +0,11 ponto. O saldo fica de 2,5% a 4,5% acima: o SCR.data soma operação por operação, e a série usa totais enviados pelos bancos.
