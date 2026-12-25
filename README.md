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

Gate 2 collects answers from current Claude models on the bank's own tasks. An arm is a model at one effort level. `configs/live.toml` holds the arms, the runs, the prices, and the spending cap.

- **Gate 2A, the pilot** (`docs/gates/GATE-2A-REPORT.md`): 216 calibration tasks, to check the graders and price the arms.
- **Gate 2B, the full run** (`docs/gates/GATE-2B-REPORT.md`): five arms on 4,000 MMLU-Pro and 967 LiveCodeBench evaluation tasks, and the routing analysis on held-out tasks. At 25% of the cost of sending every task to Opus, a router on task categories beats the best mix of single arms by 0.7 points [0.2, 1.2].
- **Gate 2C, effort, saving, and escalation** (`docs/gates/GATE-2C-REPORT.md`): three questions, one number each, with 95% intervals.
  - Does Opus need `xhigh` effort? Opus at `low` and `medium` effort answered the same tasks for 68% and 71% of the cost, with 0.8 and 0.6 points fewer right. Adding them changes the best mix of single arms by 0.00 points [-0.03, 0.15] at 25% of Opus's cost and by 0.65 points [0.43, 0.92] at 50%. This number cannot be negative.
  - What is the router worth in money? At equal quality the category router of Gate 2B is 19.4% [6.0, 32.9] cheaper than the best mix at the 25% budget. This is Gate 2B's gain in other units, added after it was known.
  - Can the cheap call say when to escalate? A router that asks Haiku first gains 0.37 points [0.05, 0.73] over the category router at 25%, and nothing measurable at 50%. This was not a blind test.

MMLU-Pro is asked with this project's own prompt, which wants the letter and nothing else. Anthropic's safeguards refused the bank's step-by-step prompt, so Claude and the bank's models are compared on LiveCodeBench only (`docs/DATA.md`).

```
make live-status  # key, Docker, spend, and progress. Sends nothing.
make live-report  # results, figures, and docs/live/NUMBERS.md of Gates 2A and 2B, rebuilt from the tables in git
make gate-2c      # the same for Gate 2C. Takes about 45 minutes.
make mlflow       # the runs of Gate 2C's escalation router on MLflow's local page
```

Commands that can spend are not Makefile targets. `uv run python -m tollgate.live run <name>` prints the projected cost and stops. It sends requests only with `--execute`, and it refuses anything that could cross the cap. Code written by a model is graded only inside a container with no network.

## The warehouse

Gate 3A (`docs/gates/GATE-3A-REPORT.md`) turns the 17 small tables of the live gates into a warehouse that can be queried in SQL. It is built and tested with dbt on DuckDB: raw tables that hold the files as they are, 17 staging and 8 intermediate views, and 19 marts with contracts. 23 parity checks rebuild every plain table of the gate reports from the marts and compare 7,533 values with the results files. All are equal at a relative tolerance of 1e-9. The warehouse reads only files in git and sends nothing.

```
make warehouse       # land the files, build, run every dbt test, lint the SQL, and compare the marts with the reports
make warehouse-sql   # a read-only prompt to type SQL at
make warehouse-docs  # dbt's pages with the lineage graph, in warehouse/target/static_index.html
```

`docs/warehouse/DESIGN.md` says what every model is. `docs/warehouse/QUESTIONS.md` has ten questions with their queries and answers. `docs/warehouse/NUMBERS.md` has every count of this section. No mart reports a router's gain: a gain is measured on held-out tasks, and that stays in the Python analysis.

## Layout

| Path | Contents |
|---|---|
| `src/tollgate/` | The package: `optim` (problem, solvers, KKT check), `data`, `predict`, `evaluate`, `live`, `warehouse`, `viz`, `results`. |
| `experiments/` | Numbered scripts that run in order, plus `run_all.py`. The live runs have their own scripts in `live/`. |
| `configs/` | Settings of the live runs, and the fixed list of their tasks. |
| `infra/` | The container that grades model-written code. |
| `warehouse/` | The dbt project of Gate 3A: seeds, models, tests, macros, and analyses. The database file is not in git. |
| `results/` | One JSON file per experiment. These files are the only source of reported numbers. |
| `figures/` | One PNG and one CSV of plotted data per figure. |
| `docs/` | `DATA.md`, `ee608/NUMBERS.md`, `live/NUMBERS.md`, `warehouse/`, the brief, gate prompts and reports, and walkthroughs. |

## Rules

- Datasets, prompts, and model answers never go into git. RouterBench states no license, so it is never redistributed.
- Every reported number names the results file and key it comes from.
- The repository is private.
