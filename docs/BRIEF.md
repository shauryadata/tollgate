# Tollgate: project brief

Working name, easy to change. Owner: Shauryaditya Singh (GitHub `shauryadata`). Written Dec 12, 2026.

This brief is the source of truth for every Claude Code session on this project. Each session runs one gate from a separate gate prompt. Read this brief in full before starting any gate.

## 1. What this is

Tollgate decides which language model answers each request so that total answer quality is as high as possible inside a fixed spending budget. The decision is a linear program. Around that optimizer the project grows into a full system: a daily evaluation run on current models, a warehouse with tested data models, a scheduled pipeline, a tracked quality predictor, a live routing API, a randomized experiment, and a dashboard.

The project has two jobs.

1. **EE 608 final project** (Applied Modeling and Optimization, Stevens, Prof. R. Chandramouli). Due Tuesday Dec 15, 2026 at 11:59 PM ET. Canvas locks the upload at that minute. The deliverable is a slide deck PDF plus source code. This repo produces the code, the numbers, and the figures. The deck is built outside this repo.
2. **Portfolio project** for AI, ML, and data roles. It continues after the course submission, one gate at a time.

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

**Data safety**
- Datasets never go into git. Download scripts fetch them, with checksums where files are fixed.
- The RouterBench file is a pandas pickle. Load it only through a restricted unpickler that allows pandas and numpy classes and nothing else. Convert to Parquet once and use Parquet afterwards.
- The response bank's `tasks_eval.jsonl` is 4.1 GB and `responses_eval.jsonl` is 942 MB. Stream them and keep only the needed fields.
- Licenses: RouterBench states no license on its dataset card, so never redistribute it, only load it from Hugging Face and cite the paper. The response bank is under ODC-BY-4.0 terms with attribution, and its GPQA rows are hash-only by design.

**Git and GitHub**
- Private repo `shauryadata/tollgate`. Do not make it public. Shaurya decides when.
- Commits are authored by Shaurya only. Never add `Co-Authored-By` or "Generated with" lines.
- Small commits with plain messages. Push after every commit.
- No secrets in the repo. Keys come from environment variables or a git-ignored `.env`.

**Writing style in the repo**
- Never use em-dashes. Use commas, parentheses, or separate sentences.
- README and docs: short full-stop sentences, plain words, no hype, no filler.
- Code comments explain why, not what. Keep them few.

**Spending and accounts**
- No gate spends money or creates an account unless its prompt says so and Shaurya confirms in that session.
- Paid API runs need a dry-run mode that prints a cost estimate first, a hard daily cap, and a hard monthly cap. Default caps: $5 a day and $60 a month, because the same Anthropic credits also pay for his other apps. Raise them only on his say-so.

**Shell gotchas on this Mac**
- The shell is zsh. Never name a variable `path`. Prefer a Python script over a long one-liner.
- Machine: MacBook, M3 Pro, 18 GB RAM. Keep memory use modest.

**Memory**
- Follow the global `~/.claude/CLAUDE.md` protocol. Search the knowledge graph for `Tollgate` and `EE 608` at the start. Store durable decisions and gotchas on the `Tollgate` entity.

**Shaurya's learning rule**
- He must be able to explain everything in this repo in an interview. Each gate ends with a plain-language walkthrough and a short "run it yourself" list of at most three commands.
- A tool is listed on his resume only after he has run it himself and can explain it.

## 5. Stack and layout

Python 3.11 or newer. Use `uv` if installed, otherwise `python3 -m venv`. Pin dependencies.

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

Later gates add `pipelines/` (Airflow), `warehouse/` (dbt), `service/` (FastAPI), `infra/`, and `dashboards/`.

## 6. Gate roadmap

Each later gate gets its own prompt, written after the previous gate's report is reviewed. Order may change.

| Gate | What it builds | Tools it gives real hands-on time with |
|---|---|---|
| 1 | Optimization core, validation, figures, EE 608 code package | NumPy, SciPy (HiGHS), CVXPY, pytest |
| 2 | Live evaluation harness on the Anthropic API (Haiku, Sonnet, Opus), cost, latency, and correctness logs, spend guard | Anthropic API, Batch API, LLM evaluation |
| 3 | Warehouse and data models: DuckDB locally, Databricks Free Edition as primary, Snowflake trial as second target | dbt, Databricks, Snowflake, SQL tests |
| 4 | Better quality predictor with tracked experiments and conformal lower bounds, to close the oracle gap | MLflow, embeddings, calibration |
| 5 | Scheduled daily pipeline: evaluate, load, model, retrain, re-solve, publish policy | Airflow, Docker |
| 6 | Routing API with a latency constraint, container, CI/CD, deployment | FastAPI, Docker, GitHub Actions, AWS |
| 7 | Randomized test of optimized policy against baseline, plus dashboard | A/B testing, Power BI |
| 8 | Energy and carbon per call, carbon budget as a second constraint, public write-up and demo | Sourced energy data, grid carbon data |

Accounts Shaurya creates only when a gate needs them: Databricks Free Edition (free, non-commercial), Snowflake trial (30 days, so start it only when Gate 3 is ready), AWS.

Not covered by this project, and never to be claimed from it: Looker, Microsoft Fabric, SAS, SAP, Kubernetes.

## 7. How a gate ends

1. All tests pass. Lint is clean.
2. `docs/gates/GATE-N-REPORT.md`: what was built, a numbers table with provenance, deviations from the prompt, problems hit, open questions.
3. `docs/walkthroughs/GATE-N-WALKTHROUGH.md`: plain-language explanation for Shaurya, with likely interview or professor questions and short answers.
4. A "run it yourself" list of at most three commands.
5. Everything committed and pushed. Then stop.
