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

## Live runs with Claude

Gate 2 collects answers from current Claude models on the bank's own tasks and prompts. An arm is a model at one effort level. `configs/live.toml` holds the arms, the runs, the prices, and the spending cap. The pilot on 216 calibration tasks is done (`docs/gates/GATE-2A-REPORT.md`). It prices the arms and plans the full run. It makes no claim about routing.

```
make live-status  # key, Docker, spend, and progress. Sends nothing.
make live-report  # pilot results, figures, and docs/live/NUMBERS.md, rebuilt from the tables in git
```

Commands that can spend are not Makefile targets. `uv run python -m tollgate.live run <name>` prints the projected cost and stops. It sends requests only with `--execute`, and it refuses anything that could cross the cap. Code written by a model is graded only inside a container with no network.

## Layout

| Path | Contents |
|---|---|
| `src/tollgate/` | The package: `optim` (problem, solvers, KKT check), `data`, `predict`, `evaluate`, `live`, `viz`, `results`. |
| `experiments/` | Numbered scripts that run in order, plus `run_all.py`. The live runs have their own scripts in `live/`. |
| `configs/` | Settings of the live runs, and the fixed list of their tasks. |
| `infra/` | The container that grades model-written code. |
| `results/` | One JSON file per experiment. These files are the only source of reported numbers. |
| `figures/` | One PNG and one CSV of plotted data per figure. |
| `docs/` | `DATA.md`, `ee608/NUMBERS.md`, `live/NUMBERS.md`, the brief, gate prompts and reports, and walkthroughs. |

## Rules

- Datasets, prompts, and model answers never go into git. RouterBench states no license, so it is never redistributed.
- Every reported number names the results file and key it comes from.
- The repository is private.
