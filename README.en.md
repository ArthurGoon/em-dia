# Em Dia

**Ask in Portuguese how much Brazil owes. The answer comes with the query behind it.**

[![The project page: a barcode where each bar is R$ 1 lent, with overdue bars in red](docs/capa.jpg)](https://arthurgoon.github.io/em-dia/)

### **[Open the page](https://arthurgoon.github.io/em-dia/)** · [Português](README.md)

A language model picks a predefined metric or writes the SQL, the code decides whether the query may run, and the result comes back with the calculation in view.

## In numbers

- **14.3 million rows** from the Central Bank of Brazil, with totals compared to the official series over 46 months.
- **18 data quality rules** check the database. If one fails, the build stops and nothing is published.
- **29 of 30** tricky questions right with the cheapest model. The same model, given only the original Central Bank file, got 17.
- **39 of 40** ordinary questions right, at US$ 0.61 per thousand. The 7 the data cannot answer were refused.

## What the prepared database adds

The same agent took the same exam twice: with what is in this repository, and with only the Central Bank file.

| 30 tricky questions | Right | Right number, missing caveat | Wrong or refused | US$ per thousand |
|---|---:|---:|---:|---:|
| Haiku 5.5, file only | 17 | 6 | 7 | 2.58 |
| Opus 5.6, file only | 23 | 7 | 0 | 40.69 |
| **Haiku 5.5, prepared database** | **29** | **0** | **1** | **0.89** |

- **The -1 code.** In the file it means "count not reported". The cheap model took -1 as a real count and got R$ 89,000 per business loan. The right value is R$ 74,000.
- **A column under another name.** Personal income bands are in `porte` (size). The cheap model said the data had no income.
- **What no model can guess.** The definition of problem assets changed in January 2025, and borrowers moved between income and company-size bands in 2025 and 2026. Eight questions depended on that caveat: with only the file, the expensive model gave it once.

The 30 questions target the points where this data misleads. They were written, and their answers fixed, before any model saw them.

## The decision: no second check

Asking the model to review its own answer seemed prudent. Measured on 40 questions with three models, it fixed none, broke none, and raised the cost per question by 54% to 103%. It is off by default, and `--configuracao verificacao` turns it on.

| 40 ordinary questions | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---:|---:|---:|
| Original file only | 36 | not measured | not measured |
| Clean database, columns explained | 38 | 39 | 39 |
| Plus definitions as text | 38 | 40 | 40 |
| **Plus ready-made metrics (default)** | **39** | **40** | **40** |
| Plus a second check | 39 | 40 | 40 |
| Cost per thousand, default | US$ 0.61 | US$ 7.47 | US$ 11.25 |

## What the data shows

- Default on rural credit to individuals went from 0.89% in December 2023 to 8.75% in October 2026. The rest of their credit went from 4.29% to 5.95%.
- The state of Tocantins moved from 26th to 1st in default among individuals, from 2.61% to 11.54%.
- Part of the rise is an accounting rule. The Central Bank [estimated](https://www.bcb.gov.br/content/ri/relatorioinflacao/202509/rpm202509b6p.pdf) that about 70% of the increase in total default in the first half of 2025 came from a rule that keeps overdue debt in the portfolio for longer. Rural default had already more than doubled in 2024, before it.

Default here is the full balance of loans with an installment more than 90 days overdue, divided by the portfolio.

## How it is scored

The returned value is compared by code with a known answer. The 96 answers that are a number or a name were recomputed in plain Python from the original files, and both paths agree. Other numbers in the text are not checked, and any refusal of an unanswerable question counts as right. Each ordinary question ran once.

Three rules changed after the answers were in and were reapplied to every model: how the mandatory caveat is recognized, accepting either December or the twelve months when a question says "the year", and a tighter tolerance for small differences. They added one right answer to 4 of the 12 scores on the clean database.

Costs are the values reported by the command-line tool on 25 December 2026, consistent with that day's [price list](https://platform.claude.com/docs/en/about-claude/pricing). They include the discount for text repeated across consecutive questions. Without it, a thousand questions would cost US$ 1.46, US$ 23.39 and US$ 43.07.

## Running it

Python 3.12. Put `scrdata_2023.zip` to `scrdata_2026.zip`, from the [open data portal](https://dadosabertos.bcb.gov.br/dataset/scr_data), in `dados/brutos`.

```bash
make instalar    # install
make dados       # build and check the database: 6 minutes, 2 GB of memory
make teste       # tests, no model calls
.venv/bin/motor "Qual estado tem a maior inadimplência?"
```

The model runs through the `claude` command or the API, with `ANTHROPIC_API_KEY` and `MOTOR_MODELO=api:claude-haiku-5-5`.

Code under the [MIT license](LICENSE). Data: SCR.data, Central Bank of Brazil, ODbL.
