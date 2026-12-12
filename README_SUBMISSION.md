# EE 608 Final Project: Budget-Constrained Routing of Language-Model Queries

Shauryaditya Singh (ssingh88). This archive holds the code, results and figures for the project.

## What the project is

Many language models can answer the same query. The strong ones answer better and cost more. I route each query to one model so that the mean answer quality is as high as possible while the mean cost stays within a budget.

I write this as a linear program. The variable `x_ij` is the share of query `i` sent to model `j`. The objective is the mean quality. Each query has one row that makes its shares sum to 1, and one more row keeps the mean cost within the budget. The problem is convex, so the KKT conditions are necessary and sufficient for optimality.

I solve it in five ways and check that they agree:

1. HiGHS, a standard LP solver.
2. Clarabel, an interior-point solver, called through CVXPY.
3. Bisection on the one-variable Lagrangian dual. The dual gives a closed-form rule: send query `i` to the model with the largest `q_ij - lam * c_ij`.
4. A projected subgradient method on the same dual, written by hand.
5. A log-barrier interior-point method with Newton steps, written by hand.

Other checks cover weak and strong duality, brute force on tiny instances, and the shadow price against a finite difference. Then I measure what routing gains on held-out queries from two public datasets. I report bootstrap intervals and the spread across random splits next to the main numbers.

## How to get the data

The datasets are not in this archive. RouterBench states no license, so I do not redistribute it. The code downloads both datasets from Hugging Face with `make data`. It checks every file against its published hash and writes Parquet files to `data/processed/`.

The RouterBench file is a pandas pickle, and unpickling can run code. It is opened only with a restricted unpickler that allows the few pandas and numpy names the file needs and nothing else. The large response-bank files are streamed, and only the fields the project uses are kept. `docs/DATA.md` lists the sources, revisions, sizes, hashes and licenses.

Please cite the datasets as follows.

- Q. J. Hu, J. Bieker, X. Li, N. Jiang, B. Keigwin, G. Ranganath, K. Keutzer, S. K. Upadhyay. RouterBench: A Benchmark for Multi-LLM Routing System. arXiv:2403.12031, 2024.
- LLM Routing Response Bank, Hugging Face dataset `Lurume/llm-routing-response-bank`, revision `547beb3`, accessed Dec 12, 2026. It is used under ODC-BY-4.0 terms with attribution. Its GPQA rows hold hashes only, by design.

## How to run

The commands need `uv` (https://docs.astral.sh/uv/). It installs Python 3.13 and the exact package versions in `uv.lock`.

```
make setup     # create the environment from uv.lock
make data      # download and check the datasets, then write Parquet
make test      # lint and unit tests
make ee608     # run every experiment: results/, figures/ and docs/ee608/NUMBERS.md
```

Without uv, use Python 3.13 and the pinned `requirements.txt`.

```
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps -e .
python -I -m tollgate.data.prepare
python -I experiments/run_all.py
```

`make ee608` runs the numbered scripts in `experiments/` in order, one at a time. Each script writes one JSON file to `results/`. The last two scripts draw the figures and write `docs/ee608/NUMBERS.md`, and they read only the results files. The time each script took is in `results/run_all.json`. On my laptop (an Apple M3 Pro) the scripts took 1,124 seconds in all.

## What each folder holds

| Path | Contents |
|---|---|
| `src/tollgate/optim/` | The problem, the solvers (LP, dual bisection, subgradient, log barrier), the KKT check, rounding to one model per query, and per-model caps. |
| `src/tollgate/data/` | Downloads with hash checks, the restricted unpickler, loaders for both datasets, and the train and test splits. |
| `src/tollgate/predict/` | The quality and cost predictors: the task-type mean and ridge regression on TF-IDF text features. |
| `src/tollgate/evaluate/` | Problem instances and cost-quality frontiers scored on held-out queries. |
| `src/tollgate/legacy.py` | My earlier feasibility code, ported unchanged, so its numbers could be reproduced before any refactoring. |
| `src/tollgate/results.py`, `src/tollgate/viz/` | Reading and writing results files, and the one figure style. |
| `experiments/` | The numbered scripts and `run_all.py`. Each script's docstring says what it checks. |
| `tests/` | Unit tests for the solvers, the data code and the results files. |
| `results/` | One JSON file per experiment. Each records the script, the git commit, the seeds and the package versions. |
| `figures/` | The figures as 300 dpi PNG files. Each has a CSV of the plotted data next to it. |
| `docs/ee608/NUMBERS.md` | Every number for the slides, with the results file and key it comes from. |
| `docs/DATA.md` | Dataset sources, hashes, licenses and citations. |
| `tools/` | The script that builds this archive. |
| `Makefile`, `pyproject.toml`, `uv.lock`, `requirements.txt`, `.python-version` | The commands above and the pinned environment. |

**AI assistance (edit this line before submitting):** I used Claude Code, an AI coding assistant from Anthropic, to help write and test the code and documentation in this archive.
