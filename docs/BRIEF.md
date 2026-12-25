# Tollgate: project brief

Working name, easy to change. Owner: Shauryaditya Singh (GitHub `shauryadata`). Written Dec 12, 2026. Updated Dec 25, 2026, after Gate 2C.

This brief is the source of truth for every Claude Code session on this project. Each session runs one gate from a separate gate prompt. Read this brief in full before starting any gate.

## 1. What this is

Tollgate decides which language model answers each request so that total answer quality is as high as possible inside a fixed spending budget. The decision is a linear program. Around that optimizer the project grows into a full system: a daily evaluation run on current models, a warehouse with tested data models, a scheduled pipeline, a tracked quality predictor, a live routing API, a randomized experiment, and a dashboard.

The project has two jobs.

1. **EE 608 final project** (Applied Modeling and Optimization, Stevens, Prof. R. Chandramouli). Done. The slide deck and the code archive were submitted in December 2026. The submitted code is commit `7578971`. `make ee608` must keep reproducing it, so later gates never change `experiments/01` to `21`, their results files, or their figures.
2. **Portfolio project** for AI, ML, and data roles. It continues one gate at a time. This is now the only active job.

## 2. Honest positioning

- The math is not new research. Budget-constrained routing with a Lagrangian dual appears in recent papers (RouterBench 2024, OmniRouter 2025, "Three Types of Cost-Aware LLM Routing" Dec 2026, "The Routing Plateau" 2026). Never describe the formulation as novel.
- What this project adds: a verified optimizer, an honest measurement of how much it saves, calibrated predictions before optimizing, and later a running system with cost and carbon accounting.
- Every number in a README, report, slide input, or commit message must come from a results file in this repo. No rounded-up claims, no numbers from memory.

### Evidence so far (feasibility test, Dec 12, 2026)

Scripts and full results: `/Users/shauryadityasingh/Downloads/EE 608/Final Project/feasibility/` (read `RESULTS.md` first).

| Test | 2023 models (RouterBench, 10,950 held-out queries) | 2026 models (response bank, 60 random splits) |
|---|---|---|
| Best single model | GPT-4, quality 0.783 at $0.00330 per query | deepseek-v4-pro, quality 0.872 at $0.00399 per task |
| Oracle (hindsight optimum) | Same quality at 2.2% of the cost | Same quality at 14.3% of the cost |
| Task-type router with the dual rule | Same quality at 30.4% lower cost (bootstrap 95% interval 20.8 to 41.5) | 0.21 points lower at half the cost, inside the noise |
| Ridge on TF-IDF text | Worse than the task-type router | Not tested |

### Evidence after Gate 1 (Dec 12, 2026)

Gate 1 replaced the feasibility scripts with a tested package. Its numbers supersede the table above. Every value and its results key is in `docs/ee608/NUMBERS.md`. The full account is in `docs/gates/GATE-1-REPORT.md`.

- RouterBench: the task-type router gains 7.7 quality points over the best mix of single models at 25% of GPT-4's cost (mean of 5 splits). The saving at GPT-4's quality is 30.4% on split 608 (bootstrap interval 20.6% to 43.0%) and ranges from 22.0% to 35.9% across splits. Lead with the first number.
- Response bank (2026 models): the family router gains 1.5 points at half the reference cost. The five models score within 2.7 points of each other, so routing has little to work with.
- The exact dual solve is 637 times faster than HiGHS on 10,950 queries on the M3 Pro. Timings depend on the machine, so always name it.

### Evidence after Gate 2A (Dec 22, 2026)

Gate 2A built the live harness and ran a pilot on the bank's calibration tasks (commit `9f8da8a`). Every value and its results key is in `docs/live/NUMBERS.md`. The full account is in `docs/gates/GATE-2A-REPORT.md`. These are calibration tasks, so they say nothing yet about routing.

- Spend: 2,548 requests for $7.48, under a $30 cap. The ledger equals tokens times price on every request.
- Graders against the bank's own scores: multiple choice 99.92% of 20,640 answers, coding 99.69% of 1,940. Both were frozen before any Claude answer was graded.
- Pilot quality, MMLU-Pro (128 tasks) and LiveCodeBench (88 tasks): `haiku-off` 85.2% and 79.5%, `haiku-med` 89.1% and 87.5%, `sonnet-low` 93.0% and 94.3%, `sonnet-med` 93.8% and 93.2%, `opus-xhigh` 96.1% and 94.3%. Each is uncertain by about 5 points.
- List cost per task spans a factor of about 50, from $0.0003 (`haiku-off`) to $0.017 to $0.020 (`opus-xhigh`). Nothing sits between Haiku ($0.0013 at most) and Sonnet ($0.007 at least).
- Asked twice, an arm changed between right and wrong on 0% to 4.7% of the tasks.
- At least 6 of the 216 pilot tasks are wrong in the benchmark itself (`results/live/disputed_tasks.json`). Scores were not changed.

### What happened in Gate 2B on Dec 23, 2026

The bank's MMLU-Pro prompt shows five worked examples and ends with "Let's think step by step". On Dec 22 Claude answered it (2 refusals in 1,280 requests). On Dec 23 Anthropic's safeguards refused 759 of 2,250 such requests with the category `reasoning_extraction`: 76% on Opus 5.6, 44% to 70% on Sonnet 5.6. The requests had not changed. The record is `results/live/refusal_check.json`. The rule that came out of it is under "Requests to a model" below.

### Evidence after Gate 2B (Dec 23, 2026)

Gate 2B ran five Claude arms on 4,000 MMLU-Pro and 967 LiveCodeBench evaluation tasks and did the routing analysis (commit `905f14b`). Every value and its results key is in `docs/live/NUMBERS.md`. The full account is in `docs/gates/GATE-2B-REPORT.md`. An independent review on Dec 24 rebuilt the single-arm table exactly and derived the headline again with separate code.

- Spend: 27,187 answers for $42.24, under a $70 cap. 10 refusals after the prompt change.
- Single arms, pooled quality and list cost per task: `haiku-med` 86.0% at $0.000230, `haiku-high` 86.1% at $0.000284, `sonnet-low` 89.2% at $0.00166, `sonnet-med` 89.6% at $0.00185, `opus-xhigh` 93.9% at $0.00553.
- **The headline.** The category router beats the best mix of single arms by 0.7 points at 25% of Opus's cost (95% interval 0.2 to 1.2) and by 1.2 points at 50% (0.6 to 1.7). At 100% it loses 0.5 points. The family router alone gains 0.5 and 0.6. Lead with the first number and its interval.
- The gain comes from sending the two families to different arms. Inside MMLU-Pro alone it is 0.2 points (-0.3 to 0.7). Inside LiveCodeBench the router never beats the mix.
- Effort changed the price of Haiku and Sonnet by 6% to 25% and not their quality.
- The answer-only prompt cut cost to 15% to 34% of the old prompt's cost on the calibration tasks. Quality moved by 0.4 to 2.3 points, inside the noise.
- The oracle reaches 96.1% on its own answers and 91.0% on second answers. Scored on second answers it still beats the best mix by 5.9 points at 10% and 3.1 points at 25%.
- Asked twice, an arm changed between right and wrong on 5.3% (`haiku-med`) down to 1.8% (`opus-xhigh`) of the MMLU-Pro tasks.
- A router that reads the question's text does no better than the category router. A cap on latency costs almost nothing up to a 50% budget.

What this means. Routing among current Claude arms on these two benchmarks gives a real and small gain. The prompt and the effort level moved cost far more. Never present the routing gain as larger than it is.

### Evidence after Gate 2C (Dec 25, 2026)

Gate 2C ran Opus at `low` and `medium` effort on the same 4,967 tasks, restated the routing gain as a saving at equal quality, and tested escalation from the cheap call's own signals (commit `d62fd4f`). The full account is in `docs/gates/GATE-2C-REPORT.md`. An independent review on Dec 25 rebuilt the seven-arm table and derived the main numbers again with separate code.

- Spend: 12,028 answers for $32.49, under a $50 cap. 4 refusals, on two questions.
- `opus-low` gets 93.1% right at 68% of the cost of `opus-xhigh`. `opus-med` gets 93.3% at 71%. That is 0.83 points fewer (95% interval 0.41 to 1.22) and 0.58 fewer (0.18 to 1.00). The step from `medium` to `xhigh` buys 0.58 points for 41% more money, or $0.28 for one more right answer at list prices.
- **Part A.** With the two arms on the menu, the best mix of single arms gains 0.00 points at 25% of Opus's cost (-0.03 to 0.15), 0.65 at 50% (0.43 to 0.92), and 1.15 at 75% (0.82 to 1.51). This number cannot be negative.
- **The router on seven arms.** The category router beats the best mix by 1.6 points at 25% (1.0 to 2.1) and by 1.2 at 50% (0.8 to 1.7). It gets 90.2% right at 25%. At equal quality that is a saving of 36.2% (24.8 to 44.8). At 75% it gains nothing, and at 100% it loses 0.7 points.
- **Part B.** On the five arms of Gate 2B the saving at equal quality is 19.4% at 25% (6.0 to 32.9) and 26.2% at 50% (15.5 to 34.2). This is Gate 2B's gain in other units and was added after that gain was known.
- **Part C.** The escalation router beats the category router by 0.37 points at 25% (0.05 to 0.73) and by 0.10 at 50% (-0.21 to 0.41). In coding alone it gains 1.6 points at 25% (0.6 to 2.6), because a task's own example tests can be run on the cheap answer. This was not a blind test. A promise of "at most 5% wrong among kept answers, with 95% confidence" could be certified in 3 of 60 splits on coding and 1 of 60 on MMLU-Pro.

How to quote these. Always name the menu a number is from, five arms or seven. Say that the router's gain ends near 75% of Opus's cost. The numbers on seven arms were in the plan before their data existed, but they are not the headline that Gate 2B fixed.

Decisions of Dec 25. The later gates serve the seven-arm menu `wide`. `claude5` stays as the record of Gate 2B. Budgets stay shares of the cost of `opus-xhigh`. A served policy uses one fixed price per budget. Not bought: `opus-high`, second answers for every task, and a planned test of asking the probe twice.

### Optimizer checks from the feasibility test

Optimizer checks on 3,000 queries by 11 models: the LP optimum equals the dual bound, the budget's shadow price equals the bisection price, at most one query is split, and a projected subgradient method reaches the optimum within 1e-8 in 400 iterations. With ridge predictions the plan promised quality 0.78 and delivered 0.67 (the optimizer's curse).

## 3. The optimization model

Sets: queries `i = 1..N`, models `j = 1..M`.

Data: `q_ij` in [0, 1] is the quality of model `j` on query `i` (true, or predicted). `c_ij > 0` is its cost in dollars. `B` is the allowed mean cost per query.

Decision: `x_ij >= 0` is the share of query `i` sent to model `j`.

```
maximize    f(x) = (1/N) * sum_i sum_j q_ij * x_ij
subject to  sum_j x_ij = 1                      for every query i
            (1/N) * sum_i sum_j c_ij * x_ij <= B
            x_ij >= 0
optional    (1/N) * sum_i x_ij <= s_j           for every model j   (traffic caps)
```

Facts to state, verify in code, and never contradict:

- **Convexity.** Objective and constraints are linear, so this is a linear program. It is a convex problem.
- **Feasible set.** N probability simplices intersected with half-spaces. It is a closed, bounded, convex polytope. It is non-empty exactly when `B >= (1/N) * sum_i min_j c_ij` (and, with caps, when the caps can absorb all traffic).
- **Existence.** A continuous objective on a non-empty compact set attains its maximum (Weierstrass).
- **KKT.** For a linear program the KKT conditions are necessary and sufficient, and strong duality holds when the problem is feasible.
- **Lagrangian** (budget relaxed, multiplier `lam >= 0`): `L(x, lam) = (1/N) * sum_i sum_j (q_ij - lam * c_ij) * x_ij + lam * B`.
- **Dual function.** `phi(lam) = lam * B + (1/N) * sum_i max_j (q_ij - lam * c_ij)`. It is convex and piecewise linear in one variable. Call it `phi`, not `g`, because the course uses `g` for the gradient.
- **Closed-form rule.** For a given price `lam`, each query goes to `argmax_j (q_ij - lam * c_ij)`. Break ties toward the cheaper model.
- **Subgradient.** `B - (1/N) * sum_i c_{i, j_i(lam)}` is a subgradient of `phi` at `lam`.
- **Shadow price.** `lam*` is the extra quality gained per extra dollar of mean budget. It is the slope of the optimal quality-versus-budget curve.
- **Almost integral.** A basic optimal solution splits at most one query when only the budget binds, and at most `1 + K` queries with `K` binding caps. Rounding the split query to its cheaper option keeps the plan feasible and costs at most `1/N` of quality.
- **With caps** (multipliers `mu_j >= 0`): each query goes to `argmax_j (q_ij - lam * c_ij - mu_j)`.

Scaling note. Costs are around 1e-5 to 1e-2 dollars, so raw-dollar prices are in the hundreds to thousands and step sizes are awkward. Work internally in normalized cost (cost divided by the mean cost of the reference model) and budget fractions `b` in (0, 1]. Report prices in both units.

Course vocabulary to keep in view for the slide deck: modeling, feasible set, convexity, KKT, Lagrangian duality, subgradient method, linear programming and its dual, penalty and barrier methods, regularized least squares (the ridge predictor), and SOCP as a later robust extension.

## 4. Standing rules for every gate

**Working method**
- One gate per session. Do exactly what the gate prompt lists. Do not start the next gate.
- Small increments: build, test, verify, then commit. Report honestly, including what failed.
- Port and verify existing code before refactoring it. Never rewrite a verified computation from memory.
- If a result disagrees with an earlier one, do not tune until it matches. Find the cause and report it.
- If something is ambiguous or a decision is Shaurya's (names, money, accounts, anything public), stop and ask.

**Truthfulness**
- Results files are the only source of numbers. Keep a provenance trail: every reported number names its file and key.
- Fit on training data only. Score on held-out data only. Fixed seeds, recorded in results.
- State uncertainty (bootstrap intervals or spread across splits) next to headline numbers.
- A number, a metric, or a check that is added after its results were known is marked as such wherever it appears.
- Do not pick the best of several variants after seeing their results and report it as the result. Name the primary variant in the plan.

**Data safety**
- Datasets never go into git. Download scripts fetch them, with checksums where files are fixed.
- The RouterBench file is a pandas pickle. Load it only through a restricted unpickler that allows pandas and numpy classes and nothing else. Convert to Parquet once and use Parquet afterwards.
- The response bank's `tasks_eval.jsonl` is 4.1 GB and `responses_eval.jsonl` is 942 MB. Stream them and keep only the needed fields.
- The pickle rule covers every dataset field, not only whole files. LiveCodeBench test cases are stored as compressed pickles. Decode them only with a restricted unpickler.
- Code written by a model is untrusted. Run it only inside a container with no network, a memory limit, a time limit, and no access to the repo or the home folder.
- Prompts and model responses never go into git. Small derived tables (scores, token counts, costs) may be committed under `results/`.
- One ruler. When bank models and Claude arms share an analysis, grade every answer with this repo's frozen graders. Show the bank's own scores beside them, never mixed in.
- A task list, an analysis plan, or a rule for dropping tasks is committed before the answers it applies to exist. Changes after that are listed in the gate report with the reason.
- Only small derived tables that are already in git may be loaded into a cloud warehouse. Prompts, answers, the text of tasks, and RouterBench never leave the Mac.
- Licenses: RouterBench states no license on its dataset card, so never redistribute it, only load it from Hugging Face and cite the paper. The response bank is under ODC-BY-4.0 terms with attribution, and its GPQA rows are hash-only by design.

**Requests to a model**
- No request asks a model to write out its reasoning, its steps, or an explanation of how it got the answer. Ask for the answer only. Reasoning belongs in thinking blocks, which this project never asks to see and never stores.
- A refusal is a result. It scores 0, it is counted, and it is never retried.
- If a kind of request is refused more than 2% of the time, stop sending it. Reword it once, so that it plainly does not ask for reasoning, and test that on a few requests. If it is still refused, stop and tell Shaurya. Never try wordings until one passes.
- Shaurya is the only one who contacts Anthropic.

**Git and GitHub**
- Private repo `shauryadata/tollgate`. Do not make it public. Shaurya decides when.
- Commits are authored by Shaurya only. Never add `Co-Authored-By` or "Generated with" lines.
- Small commits with plain messages. Run `make test` before every commit. Push after every commit.
- No secrets in the repo. Keys come from a git-ignored `.env`.
- The Anthropic key for this project is `TOLLGATE_ANTHROPIC_API_KEY` in `.env` at the repo root. Never set `ANTHROPIC_API_KEY` in the shell or in `.env`. Claude Code would then bill the API account instead of the subscription. Never print the key, and never read `.env` into a session. The harness passes the API address itself, because `ANTHROPIC_BASE_URL` is set inside a Claude Code shell and the SDK would follow it.

**Writing style in the repo**
- Never use em-dashes. Use commas, parentheses, or separate sentences.
- README and docs: short full-stop sentences, plain words, no hype, no filler.
- Code comments explain why, not what. Keep them few.

**Spending and accounts**
- No gate spends money or creates an account unless its prompt says so and Shaurya confirms in that session.
- Paid API runs need a dry-run mode that prints a cost estimate first, and a hard cap enforced in code from a spend ledger. The harness in `src/tollgate/live/` does this. Every paid request goes through it, and a new kind of prompt is measured with the free token counter before anything is sent. Each gate prompt states its own cap. Without one, the defaults are $5 a day and $60 a month, because the same Anthropic credits also pay for his other apps. Raise a cap only on his say-so.
- The provider-side guard is a Console workspace named `tollgate` with its own monthly spend limit and its own API key. Shaurya creates and sets it.

**Shell gotchas on this Mac**
- The shell is zsh. Never name a variable `path`. Prefer a Python script over a long one-liner.
- Machine: MacBook, M3 Pro, 18 GB RAM. Keep memory use modest.

**Memory**
- Follow the global `~/.claude/CLAUDE.md` protocol. Search the knowledge graph for `Tollgate` and `EE 608` at the start. Store durable decisions and gotchas on the `Tollgate` entity.

**Shaurya's learning rule**
- He must be able to explain everything in this repo in an interview. Each gate ends with a plain-language walkthrough and a short "run it yourself" list of at most three commands.
- A tool is listed on his resume only after he has run it himself and can explain it.

## 5. Stack and layout

Python 3.12 or newer (the repo runs 3.13 through `uv`). Pin dependencies.

```
tollgate/
  README.md  pyproject.toml  Makefile  .gitignore
  docs/        BRIEF.md  DATA.md  gates/  walkthroughs/  ee608/
  src/tollgate/
    data/      download, safe pickle loader, streaming extract, splits
    optim/     problem, LP solvers, dual rule, subgradient, KKT checks, toy instance
    predict/   group-mean router, ridge text router, calibration
    evaluate/  frontier, baselines, bootstrap, capacity comparison
    viz/       one figure style, one function per figure
  experiments/ numbered scripts, plus run_all
  tests/
  data/        git-ignored (raw, processed)
  results/     committed JSON and CSV
  figures/     committed PNG plus the CSV behind each figure
```

Gate 2 adds `configs/`, `src/tollgate/live/`, `experiments/live/`, `results/live/`, and `infra/`. Gate 2C adds `mlruns/`, which is git-ignored. Gate 3A adds `warehouse/` (the dbt project and a git-ignored DuckDB file), `src/tollgate/warehouse/`, and `docs/warehouse/`. Later gates add `pipelines/` (Airflow), `service/` (FastAPI), and `dashboards/`.

## 6. Gate roadmap

Each later gate gets its own prompt, written after the previous gate's report is reviewed. Order may change.

| Gate | What it builds | Tools it gives real hands-on time with |
|---|---|---|
| 1 | Done (commit `7578971`). Optimization core, validation, figures, EE 608 code package | NumPy, SciPy (HiGHS), CVXPY, pytest |
| 2A | Done (commit `9f8da8a`). Live evaluation harness on the Anthropic API. Arms are (model, effort) pairs on Haiku 5.5, Sonnet 5.6, and Opus 5.6. Spend guard, graders verified against the response bank, a pilot on the calibration tasks, and a costed plan | Anthropic API, Batch API, LLM evaluation, Docker |
| 2B | Done (commit `905f14b`). Full live run of five arms on 4,000 MMLU-Pro and all 967 LiveCodeBench evaluation tasks, then the routing analysis on live data. Since Dec 23 the MMLU-Pro questions use this project's own answer-only prompt, so the bank's models are compared on coding only | The same, plus the Gate 1 optimizer on new data |
| 2C | Done (commit `d62fd4f`). Opus at lower effort on the same tasks, the routing gain restated as cost at equal quality, and a test of escalation from the cheap call's own signals. It took over the predictor work that was planned for Gate 4 | The same, plus scikit-learn, MLflow, calibration |
| 3A | Warehouse on DuckDB with dbt: raw landing, staging, marts, tests, and parity with the reports. No account and no spend | dbt, DuckDB, SQL, data modeling |
| 3B | The same dbt project on Databricks Free Edition and on a Snowflake trial | Databricks, Snowflake |
| 4 | Done inside Gate 2C | |
| 5 | Scheduled daily pipeline: evaluate, load, model, retrain, re-solve, publish policy | Airflow, Docker |
| 6 | Routing API with a latency constraint, container, CI/CD, deployment | FastAPI, Docker, GitHub Actions, AWS |
| 7 | Randomized test of optimized policy against baseline, plus dashboard | A/B testing, Power BI |
| 8 | Energy and carbon per call, carbon budget as a second constraint, public write-up and demo | Sourced energy data, grid carbon data |

Accounts Shaurya creates only when a gate needs them: Databricks Free Edition (free, non-commercial), Snowflake trial (30 days, so start it only when Gate 3B is ready), AWS.

Not covered by this project, and never to be claimed from it: Looker, Microsoft Fabric, SAS, SAP, Kubernetes.

## 7. How a gate ends

1. All tests pass. Lint is clean.
2. `docs/gates/GATE-N-REPORT.md`: what was built, a numbers table with provenance, deviations from the prompt, problems hit, open questions.
3. `docs/walkthroughs/GATE-N-WALKTHROUGH.md`: plain-language explanation for Shaurya, with likely interview or professor questions and short answers.
4. A "run it yourself" list of at most three commands.
5. Everything committed and pushed. Then stop.
