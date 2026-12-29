# Em Dia

**Pergunte em português quanto o Brasil deve. A resposta vem com a consulta que a sustenta.**

[![A página do projeto: um código de barras em que cada barra é R$ 1 emprestado, e as atrasadas aparecem em vermelho](docs/capa.jpg)](https://arthurgoon.github.io/em-dia/)

### **[Abrir a página](https://arthurgoon.github.io/em-dia/)** · [English](README.en.md)

Um modelo de linguagem escolhe uma métrica pronta ou escreve o SQL, o código confere se a consulta pode rodar e o resultado volta com a conta à mostra.

## Em números

- **14,3 milhões de linhas** do Banco Central, com os totais comparados às séries oficiais em 46 meses.
- **18 regras de qualidade** conferem a base. Se uma falha, a montagem para e nada é publicado.
- **29 de 30** perguntas com pegadinha certas com o modelo mais barato. O mesmo modelo, só com o arquivo original do Banco Central, acertou 17.
- **39 de 40** perguntas comuns certas, a US$ 0,61 por mil. As 7 que a base não responde foram recusadas.

**A decisão que saiu daí:** pedir ao modelo que revise a própria resposta parecia prudente. Encareceu cada pergunta de 54% a 103% e não consertou nenhuma. Ficou desligada.

## O que a base pronta resolve

O mesmo agente fez a mesma prova de duas formas: com o que está aqui e só com o arquivo do Banco Central.

| 30 perguntas com pegadinha | Certas | Conta certa, sem o aviso | Erradas ou recusadas | US$ por mil |
|---|---:|---:|---:|---:|
| Haiku 5.5, só com o arquivo | 17 | 6 | 7 | 2,58 |
| Opus 5.6, só com o arquivo | 23 | 7 | 0 | 40,69 |
| **Haiku 5.5, com a base pronta** | **29** | **0** | **1** | **0,89** |

- **O código -1.** No arquivo, ele quer dizer "quantidade não informada". O modelo barato tratou o -1 como quantidade de verdade e chegou a R$ 89 mil por operação de empresa. O certo é R$ 74 mil.
- **A coluna com outro nome.** A faixa de renda das pessoas fica em `porte`. O modelo barato respondeu que a base não tinha renda.
- **O que nenhum modelo adivinha.** A definição de ativo problemático mudou em janeiro de 2025, e as faixas de renda e de porte trocaram de clientes em 2025 e 2026. Oito perguntas dependiam desse aviso: só com o arquivo, o modelo caro avisou em uma.

Como a prova foi feita, a tabela das 40 perguntas comuns e os limites estão em [avaliacao](avaliacao/README.md).

## O que os dados mostram

- **O campo passou a atrasar mais que o resto.** A inadimplência do crédito rural das pessoas físicas foi de 0,89% em dezembro de 2023 para 8,75% em outubro de 2026. No resto do crédito delas, de 4,29% para 5,95%.
- **O Tocantins foi de 26º para 1º** entre os estados com maior inadimplência de pessoas físicas. Sem o crédito rural, também termina em primeiro.
- **Parte da alta é regra contábil.** O Banco Central [estimou](https://www.bcb.gov.br/content/ri/relatorioinflacao/202509/rpm202509b6p.pdf) que cerca de 70% do aumento da inadimplência total no primeiro semestre de 2025 veio de uma norma nova. O rural já tinha mais que dobrado em 2024, antes dela.
- **Uma comparação que engana.** Quem ganha mais de 20 salários mínimos parece ter ido de 1,13% para 6,17%. Só que, em julho de 2025, a carteira desse grupo cresce R$ 156 bilhões em um mês, com o total quase parado: o grupo não é o mesmo. O programa avisa quando a pergunta cruza uma quebra dessas.

## Como funciona

1. **O modelo escolhe a próxima ação:** olhar as tabelas, pedir uma métrica pronta ou escrever SQL.
2. **O código decide o que roda.** Só passa um SELECT agregado, em tabela descrita. O banco abre só para leitura, com limite de tempo e de linhas.
3. **Cada conta tem uma definição só.** Inadimplência é o saldo das operações com parcela vencida há mais de 90 dias, dividido pela carteira.
4. **Filtro que não acha nada vira aviso.** Procurar `'%rural%'` não encontra `Financiamentos rurais` e não dá erro. O programa testa cada filtro contra os valores que existem.
5. **Sem dado, sem resposta.** O que a base não traz é recusado, com o motivo.

O que é do assunto fica em `base/`. Trocar de assunto é trocar essa pasta. Há também uma API e um servidor MCP.

## Como rodar

Python 3.12. A base ocupa 1 GB, e a montagem leva 6 minutos com 2 GB de memória.

```bash
make instalar
# baixe scrdata_2023.zip a scrdata_2026.zip em dados/brutos, de
# https://dadosabertos.bcb.gov.br/dataset/scr_data
make dados       # monta a base, testa a qualidade e confere a descrição
make teste       # não chama modelo nenhum
make api         # http://127.0.0.1:8000/docs
.venv/bin/motor "Qual estado tem a maior inadimplência?"
```

O modelo roda pelo comando `claude` ou pela API, com `ANTHROPIC_API_KEY` e `MOTOR_MODELO=api:claude-haiku-5-5`.

```text
base/          tabelas, métricas, dimensões, regras de qualidade, perguntas e achados
src/motor/     agente, trava de SQL, métricas, segunda checagem, pipeline, API e MCP
avaliacao/     rodadas, notas, gabarito refeito e resultados
ferramentas/   comparação com as séries oficiais, busca de quebras e dados da página
testes/        rodam com uma base pequena, inventada
docs/          a página
```

**Ferramentas:** Python, DuckDB, FastAPI, MCP e JavaScript puro. Código com [licença MIT](LICENSE). Dados: SCR.data, Banco Central do Brasil, licença ODbL.
