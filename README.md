# Tollgate

Budget-constrained routing of language-model queries, solved as a linear program.

Each query goes to one of several models. The plan maximizes mean quality while the mean cost stays within a budget. The repository solves the LP with HiGHS, with Clarabel, by bisection on the one-variable dual, with a projected subgradient method and with a log-barrier method written by hand. It checks the solutions against each other and against the KKT conditions, then measures held-out gains on RouterBench and the LLM Routing Response Bank.

## Run

```
make setup        # environment from uv.lock (Python 3.13)
make data         # download, hash-check and convert both datasets (see docs/DATA.md)
make test         # ruff and pytest
make ee608        # every experiment: results/, figures/ and docs/ee608/NUMBERS.md
make submission   # the course archive EE608_FinalProject_ssingh88_code.zip
```

## Layout

| Path | Contents |
|---|---|
| `src/tollgate/` | The package: `optim` (problem, solvers, KKT check), `data`, `predict`, `evaluate`, `viz`, `results`. |
| `experiments/` | Numbered scripts that run in order, plus `run_all.py`. |
| `results/` | One JSON file per experiment. These files are the only source of reported numbers. |
| `figures/` | One PNG and one CSV of plotted data per figure. |
| `docs/` | `DATA.md`, `ee608/NUMBERS.md`, the brief, gate prompts and reports, and walkthroughs. |

## Rules

- Datasets never go into git. RouterBench states no license, so it is never redistributed.
- Every reported number names the results file and key it comes from.
- The repository is private.
