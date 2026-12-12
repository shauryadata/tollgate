# Gate 1: optimization core and EE 608 code package

You are working for Shauryaditya Singh on the Tollgate project. Read `BRIEF.md` in this same folder in full before doing anything. Its standing rules apply to this whole session.

Then read `/Users/shauryadityasingh/Downloads/EE 608/Final Project/feasibility/RESULTS.md` and skim the scripts beside it. They are the verified reference implementation for this gate.

## Goal

Turn the feasibility scripts into a tested, reproducible Python package that solves the budget-constrained routing problem, proves the solution is right in several independent ways, measures the savings honestly on two public datasets, and writes every number and figure the EE 608 slide deck needs.

This gate spends no money, creates no cloud account, and makes nothing public.

## Step 0. Setup

1. Create the repo at `~/projects/tollgate` with the layout from the brief. Copy `BRIEF.md` to `docs/BRIEF.md` and this file to `docs/gates/GATE-1-PROMPT.md`.
2. Python environment with pinned dependencies: numpy, scipy, pandas, pyarrow, scikit-learn, matplotlib, cvxpy (with the Clarabel solver), requests, pytest, ruff.
3. `git init`, then create the private GitHub repo `shauryadata/tollgate` with `gh` and push. Commits carry no AI attribution lines.
4. Makefile targets: `setup`, `data`, `test`, `ee608`, `submission`.

## Step 1. Data layer

1. **RouterBench.** Download `routerbench_0shot.pkl` from `https://huggingface.co/datasets/withmartian/routerbench/resolve/main/routerbench_0shot.pkl`. Verify sha256 `ba4f77f19517610a707c374e99322d7750c30fc4ae7ff5527888595a1e65d36d`. Load it only with the restricted unpickler (port `load_rb.py`). Write Parquet. Expected shape: 36,497 rows, 11 models, 86 task types, no missing quality or cost.
2. **Response bank.** From `https://huggingface.co/datasets/Lurume/llm-routing-response-bank/resolve/main/` fetch `scores_cal.jsonl` and `scores_eval.jsonl` whole. Stream `responses_cal.jsonl`, `responses_eval.jsonl`, `tasks_cal.jsonl`, and `tasks_eval.jsonl`, keeping only ids, family, subset, category, cost, token counts, finish reason, prompt length, and the first 1,500 characters of the prompt (port `extract_stream.py`). Write Parquet. Expected: 13,059 evaluation tasks, 256 calibration tasks, 5 models, 6 evaluation cells with no cost (fill with that model's mean cost in the family, they are scored 0).
3. `docs/DATA.md`: source, size, license terms, citation, and what each processed file contains.
4. Tests: the restricted unpickler must reject a crafted pickle that references `os.system`. Shape and null checks run when the data is present and skip cleanly when it is not.

## Step 2. Reproduce the feasibility numbers first

Port the feasibility computations with the same seeds and the same split logic (30% test split stratified by task type with seed 608, task types with fewer than 5 rows pooled for stratification only). Before any refactor, reproduce these on the primary split:

| Quantity | Expected |
|---|---|
| RouterBench test size | 10,950 |
| GPT-4 on test | quality 0.7833, cost 0.003298 |
| Oracle max quality and its cost | 0.9142 at 0.000231 |
| Oracle cost to match GPT-4 quality | 7.325e-05 (97.8% saving) |
| Task-type router, saving at GPT-4 quality | 30.4% |
| Task-type router at 25% of GPT-4 cost, against mixing single models | 0.7561 against 0.6767 |
| Ridge text plus task router, max quality | 0.744 |
| LP optimum at 2% and 5% budget (3,000-query subsample, rng seed 608) | 0.739769 and 0.904202 |
| Budget shadow price at 2% and 5% budget, in raw dollar units | 6729.48 and 93.00 |
| Response bank reference (deepseek-v4-pro), 60 splits | quality 0.8718, cost 0.00399 |
| Family router at half the reference cost, against mixing single models | 0.8697 against 0.8546 |
| Response bank oracle | quality 0.9376, 85.7% saving at reference quality |

Tolerance: 0.002 in quality, 1.5 points in saving percentages. The feasibility run used Python 3.13.18, numpy 2.5.3, pandas 3.0.5, scipy 1.18.1, scikit-learn 1.9.1. If a number falls outside tolerance, do not tune. Find the cause, write it in the report, and continue.

## Step 3. Optimization core (`src/tollgate/optim/`)

1. **Problem object.** Holds `Q`, `C`, the budget, optional caps, the reference model, and the normalized-cost scaling from the brief. Detects infeasibility up front (budget below the cheapest possible plan, or caps that cannot absorb all traffic) and says why.
2. **LP solvers.** (a) SciPy `linprog` with HiGHS on sparse matrices, returning the plan and all dual values. (b) A CVXPY formulation solved with Clarabel, as an independent toolbox check.
3. **Dual rule.** The closed-form assignment for a price, the dual function `phi`, and bisection for the smallest price that meets the budget.
4. **Projected subgradient method** on `phi`, written by hand. Two step rules: diminishing `a / sqrt(k)` and Polyak. Record the full history. Compare with bisection.
5. **KKT report.** For a returned solution: primal feasibility, dual feasibility, complementary slackness, and stationarity residuals, with one overall pass or fail at a stated tolerance.
6. **Rounding.** Turn the LP plan into one model per query (split query goes to its cheaper option). Report the quality lost and confirm the budget still holds.
7. **Caps variant.** Budget plus per-model traffic caps. Return the cap prices. Compare against the first-come-first-served greedy policy whose price is tuned to spend the same budget (port `feas_rb_cap.py`).
8. **Toy instance** for the slides, solved by hand in a docstring and checked in a test. Two queries, two models. Qualities: easy query 0.9 (cheap) and 1.0 (strong), hard query 0.3 (cheap) and 0.9 (strong). Costs: cheap 1, strong 10, for both queries. Solve for total budgets 11 and 15.5. Expected: at 11 the hard query goes to the strong model for total quality 1.8. At 15.5 the hard query goes strong and half of the easy query goes strong, for total quality 1.85, with price 0.1 / 9 per unit of cost. Budget 11 sits on a kink of the curve, so its price is not unique (any value from 0.1 / 9 to 0.6 / 9 is valid, and HiGHS returns 0.6 / 9). Say so in the docstring.

## Step 4. Validation suite

Each item writes a results file and has at least one test.

1. **Solver agreement.** HiGHS, CVXPY with Clarabel, bisection on the dual, and the subgradient method on subsamples of 200, 1,000, and 3,000 queries at budget fractions 2%, 5%, 10%, and 25%. Report objective differences and shadow-price differences.
2. **Duality.** Weak duality (`phi(lam)` is never below the LP optimum, for a grid of prices) and strong duality at the optimal price.
3. **Brute force.** On tiny instances (at most 8 queries and 3 models) enumerate every one-model-per-query plan. The LP optimum must be at least the best enumerated plan, and the rounded LP plan must be within one query of the LP optimum. Also report how far the pure dual rule lands (ties broken toward the cheaper model), because tied queries can cost it more than one query. The feasibility run saw a gap of about two queries at the 2% budget.
4. **Random instances.** Seeded property checks: cost of the dual-rule plan never increases as the price rises, at most one split query without caps, at most `1 + K` with `K` binding caps.
5. **Sensitivity.** The shadow price equals the finite-difference slope of optimal quality against budget, wherever the curve is differentiable.
6. **Scaling.** LP time against dual-rule time for 500 up to all test queries.
7. **Numerical behavior.** Show the subgradient method in raw dollar units against normalized units (iterations to reach 1e-6). Record anything unstable or surprising. This feeds the "difficulties" slide, so report it plainly.
8. **Infeasibility.** Budgets below the minimum and impossible caps are caught with a clear message.

## Step 5. Predictors and the held-out evaluation

1. **Predictors.** Group-mean router (task type for RouterBench, family and category for the response bank). Ridge regression on TF-IDF text, with and without the task label (this is regularized least squares, keep the penalty explicit and try at least three penalty values chosen on a validation fold inside the training split).
2. **Frontiers.** For each predictor, sweep the price, score on held-out data, and take the upper envelope. Baselines: every single model, the best mix of single models, and the oracle.
3. **Uncertainty.** Bootstrap the held-out queries 1,000 times for the RouterBench headline numbers. Repeat the RouterBench split with seeds 608 to 612 and report the spread. Keep the 60-split protocol for the response bank, with deepseek-v4-pro as the fixed reference. Also run the response bank's own design: fit on the 256 calibration tasks, score on all evaluation tasks.
4. **Optimizer's curse.** For each predictor, at budget fractions 5%, 10%, and 25%, report planned quality against delivered quality. Then test two simple fixes on the group-mean and ridge predictors: a lower confidence bound (prediction minus a multiple of its standard error) and shrinkage toward the global mean. Report whether the gap closes and whether delivered quality changes. Do not oversell a fix that does not help.

## Step 6. Figures and slide inputs

One style module, colorblind-safe, 300 dpi PNG, readable at slide size. Every figure also writes the CSV behind it.

1. Cost against quality on RouterBench: single models, best mix, task-type router, oracle. Log cost axis.
2. The same for the response bank.
3. The dual function `phi` against price, with the optimal price marked.
4. Subgradient convergence (best dual value minus optimum, log scale), both step rules, plus the normalized against raw comparison.
5. Shadow price against budget, shown as the slope of the optimal curve.
6. LP time against dual-rule time as the number of queries grows.
7. Planned against delivered quality per predictor, before and after the fixes.
8. Caps: LP against tuned greedy, and the cap prices.
9. The toy instance: its four possible plans as points, the LP frontier, and the two budgets.

Then write `docs/ee608/NUMBERS.md`: every number that could appear on a slide, each with its results file and key. Group it under the deck's sections: Problem Description, Optimization Model, Proposed Solution, Validating Solution, Key Insights, Major Conclusions, Suggestions for Improvement.

## Step 7. Package for the course

1. `make ee608` runs everything from processed data to results and figures.
2. `make submission` builds `EE608_FinalProject_ssingh88_code.zip`: source, experiments, tests, results, figures, pinned requirements, and a `README_SUBMISSION.md` (what the project is, how to get the data, how to run, what each folder holds). No raw data, no `.git`. Write that README in Shaurya's voice: short full-stop sentences, full punctuation, no em-dashes, no semicolons. End it with one clearly marked line acknowledging AI assistance for him to edit, because the course syllabus requires outside assistance to be acknowledged.
3. Copy the zip to `/Users/shauryadityasingh/Downloads/EE 608/Final Project/`.
4. Copy `figures/`, `docs/ee608/NUMBERS.md`, `docs/gates/GATE-1-REPORT.md`, and `docs/walkthroughs/GATE-1-WALKTHROUGH.md` to `/Users/shauryadityasingh/Downloads/EE 608/Final Project/deck_inputs/`. The slide deck is built from that folder in another session.

## Stretch, only after everything above passes

A log-barrier interior-point solve of a small instance (about 50 queries, 4 models), written by hand with Newton steps, to show the central path reaching the same optimum as the other solvers. The course covered barrier methods, so this strengthens the validation slide.

## Finish

Follow section 7 of the brief. In `GATE-1-REPORT.md` include the Step 2 table with expected and obtained values side by side, the test count, total runtime of `make ee608`, and the three commands Shaurya should run himself. Then stop. Do not start Gate 2.
