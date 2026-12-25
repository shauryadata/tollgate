# The warehouse: design

Written on December 25, 2026, before any model exists. Gate 3A builds what this page says. What changes on the way
is listed in `docs/gates/GATE-3A-REPORT.md` with its reason.

The warehouse holds the answers of Gates 2A, 2B and 2C as tables that anyone can query in SQL. One sentence must be
true at the end, and a test must prove it: every table of the reports that is a plain count, mean, or sum can be
rebuilt from the marts in SQL, to the last digit.

It sends no request and spends nothing. It reads the files that the earlier gates committed and changes none of them.

## 1. The tool

**dbt Core 1.12.8 with `dbt-duckdb` 1.12.0 on DuckDB 2.0.1.** The linter is `sqlfluff` 4.6.1 with
`sqlfluff-templater-dbt` 4.6.1. Every version is pinned in `warehouse/pyproject.toml` and locked in
`warehouse/uv.lock`.

The reason, from the docs and from PyPI as read on December 25, 2026:

- dbt v2, the Rust engine, was released on September 14, 2026. The table of supported platforms on
  docs.getdbt.com (updated December 16, 2026) lists Snowflake, Databricks and DuckDB (command line only) as
  "Generally available" on v2. By the gate's rule that points to v2.
- v2 ships as two packages. The standard one, `dbt` 2.0.20, is under the dbt Product Licensing Agreement, which is
  proprietary. Accepting an agreement is Shaurya's decision, and he has been asked. Its PyPI page still classes it
  as Beta. The open-source one, `dbt-oss` 2.0.15, is Apache 2.0 and its PyPI page classes it as Alpha. It has no
  linter.
- The page for DuckDB on v2 says that some features of `dbt-duckdb` are not supported yet. `sqlfluff`'s dbt templater
  needs `dbt-core` below 2, so on v2 the only linter is `dbt lint`, which is in the proprietary package.
- dbt Core 1.12 is still fully supported, is Apache 2.0, needs no agreement, and has adapters for all three
  platforms (`dbt-duckdb` 1.12.0, `dbt-databricks` 1.13.2, `dbt-snowflake` 1.12.6).

So the engine is dbt Core 1.12.8, and the project is written so that v2 accepts it too:

- no deprecation warning is left, and the build runs with warnings as errors,
- `dbt parse --use-v2-parser` must pass. dbt Core 1.12 ships v2's parser for exactly this check,
- nothing that v2 rejects is used: no unused config path, no unknown key in a YAML file, no `-m` flag, no macro or
  generic test that does not exist, no `var()` without a value, no custom config outside `meta`,
- every seed pins its column types, because v2 may read a date where v1 reads text.

Moving to v2 later means changing the environment file. If Shaurya accepts the agreement, the standard package
replaces `dbt-core` and `dbt-duckdb`. The models do not change.

**Its own environment.** dbt Core cannot be installed beside the pins of the analysis: it needs protobuf 6 and
python-dateutil 2, and the analysis resolves to protobuf 7.37.1 and python-dateutil 4.0.0. So dbt lives in its own
locked environment in `warehouse/`, and no pin of the analysis moves. DuckDB alone moves nothing, so `duckdb==2.0.1`
joins the main environment as its own dependency group. The loader and the parity test need it there. Both
environments hold the same DuckDB version, so both read the same file.

dbt's anonymous usage statistics are turned off in `dbt_project.yml` and in the Makefile.

## 2. The folder

```
warehouse/
  pyproject.toml, uv.lock     the dbt environment
  dbt_project.yml             the project
  profiles.yml                one DuckDB target, the file's path from TOLLGATE_WAREHOUSE
  seeds/                      small CSV files written by a script from the config and the code
  models/staging/             one view per source: renames and casts, nothing else
  models/intermediate/        which rows count, cost from tokens and prices, pooled weights
  models/marts/               the tables that people query
  macros/                     this project's macros: every function that may differ between engines
  tests/                      singular tests: the rules of the harness
  analyses/                   the questions of Step 6, and the queries of the parity test
  tollgate.duckdb             the database, git-ignored
src/tollgate/warehouse/       the loader, the seed writer, the plan table, the runner of dbt
tests/test_warehouse*.py      what `make test` runs
```

In the database, the landed files are in schema `raw`, the seeds in `seeds`, and the three layers in `staging`,
`intermediate` and `marts`.

## 3. Sources

The sources are files in git and nothing else: not the git-ignored store, not a prompt, not an answer, not the text of
a task. RouterBench stays out. `results/live/escalation_runs.csv` stays out too: it is a result of Gate 2C's part C
and not a record of answers.

**Landing.** The loader puts each file into one table of schema `raw`, as it is: every column as text, an empty cell
as an empty text. It adds four columns: `_file` (the path in the repo), `_file_sha256`, `_row` (the row number in the
file, from 1, the header not counted) and `_loaded_at` (UTC). Loading a file a second time changes nothing. A file
whose hash has changed is taken out and loaded again. The loader can stop after a named gate. A row's gate is the gate
of its `run` where the file holds more than one gate, and the gate of the file otherwise.

| Raw table | File | One row is | Key | Rows | Gate |
|---|---|---|---|---|---|
| `raw.pilot_scores` | `results/live/pilot_scores.csv` | One graded answer of Gate 2A | task, arm, run, sample | 1,948 | 2A |
| `raw.eval_scores` | `results/live/eval_scores.csv` | One graded answer of Gate 2B or 2C | task, arm, run, sample | 44,652 | of its run |
| `raw.eval_token_limit` | `results/live/eval_token_limit.csv` | One cut-off answer asked again with more room | task, arm, run, sample | 62 | 2B |
| `raw.pilot_spend`, `raw.eval_spend`, `raw.effort_spend` | `results/live/*_spend.csv` | One chunk of requests that was sent: a batch, or one request | chunk | 190, 310, 117 | 2A, 2B, 2C |
| `raw.pilot_plans`, `raw.eval_plans`, `raw.effort_plans` | `results/live/*_plans.csv` | The projection made before a run, for one arm and family | run, arm, family | 40, 53, 16 | 2A, 2B, 2C |
| `raw.bank_scores` | `results/live/bank_scores.csv` | One stored answer of a model of the bank to a task in use, graded by us and by the bank | task, model | 25,915 | 2B |
| `raw.pilot_bank` | `results/live/pilot_bank.csv` | The same for the calibration tasks, as Gate 2A exported it | task, model | 1,080 | 2A |
| `raw.public_tests` | `results/live/public_tests.csv` | The code of one probe answer, run on the task's public tests | task, arm, run, sample | 2,510 | 2C |
| `raw.judge_verdicts` | `results/live/judge_verdicts.csv` | One answer read by the judge | answer | 600 | 2A |
| `raw.live_manifest` | `configs/live_manifest.csv` | One task in use | task | 5,183 | always |
| `raw.live_flags` | `configs/live_flags.csv` | One flag on one task | task, flag | 26 | always |
| `raw.live_prompts` | `configs/live_prompts.csv` | The fingerprint of the answer-only prompt of one task | task, prompt | 4,128 | always |
| `raw.category_plan` | `results/warehouse/category_plan.csv` | The share of one category that the category plan sends to one arm, at one budget, on one menu | menu, budget, category, arm | new | 2C |

The three score files hold 46,662 answers together.

**The plan table** is the one new file. A script calls the existing routing code (`tollgate.live.analysis.plan`, the
category router, fitted on all evaluation tasks, pooled workload) for both menus and the five budgets of Gate 2C, and
writes the shares. No new math. The file is committed, so the warehouse still rebuilds from a clone, and a test checks
that it equals what the routing code gives.

**Seeds.** A script writes them into `warehouse/seeds/` from `configs/live.toml` and from the constants of the
analysis code. They are never typed by hand. A test regenerates them in memory and fails if a committed seed differs.

| Seed | One row is | Key | From |
|---|---|---|---|
| `seed_arms` | One arm: model, thinking, effort, the day it was retired | arm | `live.toml` |
| `seed_prices` | One model: list price of input and of output per million tokens | model | `live.toml` |
| `seed_modes` | One way to send a request and what share of the list price it is billed at | mode | `live.toml` (`batch_multiplier`) |
| `seed_runs` | One run: gate, purpose, mode, sample, split, and whether its answers count | run | `live.toml`, and `RUNS` in the analysis |
| `seed_caps` | One gate and its cap in dollars | gate | `live.toml` |
| `seed_families` | One family: its size in the bank, and the prompt whose answers count | family | `FAMILY_SIZE`, `WORDING` |
| `seed_workload_families` | One family of one workload. Pooled has both | workload, family | `WORKLOADS` |
| `seed_menus` | One arm of one menu, its place, and whether it is the reference | menu, arm | `effort.menus()` |
| `seed_effort_steps` | Two arms that are compared: a step up in effort, or a new arm against the reference | kind, from, to | `effort.STEPS`, `NEW_ARMS`, `REF` |
| `seed_budgets` | One budget, as a share of the cost of the reference arm | budget | `effort.FRACTIONS` |

The gate names four seeds. The other six hold rules that live in the code as constants, and the models need them.

## 4. Models

### Staging: views, one per source

`stg_pilot_scores`, `stg_eval_scores`, `stg_eval_token_limit`, `stg_pilot_spend`, `stg_eval_spend`,
`stg_effort_spend`, `stg_pilot_plans`, `stg_eval_plans`, `stg_effort_plans`, `stg_bank_scores`, `stg_pilot_bank`,
`stg_public_tests`, `stg_judge_verdicts`, `stg_manifest`, `stg_flags`, `stg_prompts`, `stg_category_plan`.

Each one renames, turns an empty text into null, and casts. One row is what one row of its source is, with the same
key. Files of the same shape share one macro, so the casts are written once.

### Intermediate: views

| Model | One row is | Key | What it decides |
|---|---|---|---|
| `int_answers` | One graded answer of any score file | task, arm, run, sample | Adds gate, mode, model, split, category. Recomputes the cost from tokens and prices. Marks refusals and cut-offs. Marks whether the answer counts, and whether it is in the main tables |
| `int_main_answers` | The first answer of one arm to one evaluation task, of the answers that count | task, arm | The rows of the main tables of Gates 2B and 2C |
| `int_task_weights` | One task of the main tables in one workload | workload, task | The pooled weight: each family weighs what it weighs in the bank |
| `int_arm_points` | One arm of one menu in one workload | menu, workload, arm | Its mean cost and mean quality: one point of the plane in which the envelope is drawn |
| `int_answer_pairs` | The first and second answer of one arm to one task | set, task, arm | Pairs for the noise tables: the pilot's, and the main runs' |
| `int_spend_chunks` | One chunk that was sent, of any gate | chunk | Adds the gate and the day |
| `int_plans` | One projection before a run, of any gate | run, arm, family | Adds the gate |

**Which answers count.** As `evaluation.load_answers` has it: the run is one of p1, p2, b0, b1, c0, c1, c2, d0, d1,
d2, and the prompt is the one that counts in the family (answer-only for MMLU-Pro, the bank's for LiveCodeBench). The
main tables take, of these, the evaluation split and the first sample.

**Pooled weight.** As `routing.weights` has it: a task of family f weighs (size of f in the bank / size of both) times
(tasks in the table / tasks of f in the table). The sizes are 11,904 and 967.

### Marts: tables, each with a contract

| Mart | One row is | Key | Built | It must equal |
|---|---|---|---|---|
| `fct_answers` | One graded answer, with keys to task, arm and run | answer | incremental | Row counts of the three score files |
| `fct_bank_answers` | One stored answer of a model of the bank to a task in use | task, model | table | Row count of `bank_scores.csv` |
| `fct_judge_verdicts` | One answer read by the judge | answer | table | Row count of `judge_verdicts.csv` |
| `fct_public_test_runs` | The code of one probe answer on the public tests | answer | table | Row count of `public_tests.csv` |
| `fct_spend` | A gate, run, arm and day: requests, projected, worst case, billed | gate, run, arm, day | table | Ledger totals $7.4801, $42.2367, $32.4858 |
| `dim_tasks` | One task in use: family, subject or difficulty, split, place, flags | task | table | The task list |
| `dim_arms` | One arm: model, effort, prices, retired or not | arm | table | The config |
| `dim_runs` | One run: gate, mode, split, whether it counts | run | table | The config |
| `dim_menu_arms` | One arm of one menu | menu, arm | table | The menus of the analysis |
| `mart_arm_summary` | An arm in a workload on a menu: tasks, share right with Wilson interval, mean list cost, mean billed cost, mean tokens, refusals, cut-offs | menu, workload, arm | table | Five-arm table of Gate 2B, seven-arm table of Gate 2C |
| `mart_arm_by_category` | An arm in a category: tasks, share right, mean cost | category, arm | table | `live/effort` `by_category`, `live/evaluation` `by_category` |
| `mart_effort_steps` | Two arms compared in a workload: added quality, tasks better and worse, added cost, cost of one more right answer | kind, workload, from, to | table | `live/effort` `steps` and `against_reference` |
| `mart_best_mix_points` | One point of the upper envelope of single arms, per menu and workload, on all tasks | menu, workload, arm | table | `legacy.upper_envelope` on the same points |
| `mart_best_mix_budgets` | The quality of the best mix at one budget, per menu and workload, on all tasks | menu, workload, budget | table | `legacy.q_at_cost` on the same envelope |
| `mart_arm_pairs` | Two arms in a family or in both: both right, only the first, only the second, neither | scope, first arm, second arm | table | A count in Python on the same rows |
| `mart_two_answers` | An arm in a family: tasks asked twice, and how often its two answers differ in right and wrong | set, family, arm | table | Noise tables of Gates 2A, 2B and 2C |
| `mart_refusals` | A day, a family, a prompt and an arm: answers, refusals, cut-offs | day, family, prompt, arm | table | Refusal counts of the reports |
| `mart_spend_by_run` | A run: requests, projected before the run, projected when sent, billed, running total of its gate, cap | run | table | Spend tables of the three reports |
| `mart_plan_in_use` | A budget, a menu and a category: where the plan sends it, its quality and cost on all tasks, in sample | menu, budget, category | table | The routing code on all tasks |

The gate asks for the first, the dimensions, and the nine after them. `fct_bank_answers`, `fct_judge_verdicts`,
`fct_public_test_runs` and `mart_spend_by_run` are added, because the gate names their files as sources and the
reports have tables of them. The best mix is two marts, because its points and its budgets are two kinds of row.

**The incremental mart.** `fct_answers` takes only the rows that were landed after its newest row, and replaces a row
that it already has by its key. Step 4 proves that this gives the same table as building from nothing.

**What a mart may claim.** A mart describes the answers that exist. No mart reports a router's gain. The plan is
fitted and scored on the same tasks, so its quality and cost carry `in_sample` in the column name and in the
description. The best mix is drawn on all tasks, and its description says so.

**Wilson interval.** One macro, with z = 1.959963984540054 as in `report.wilson`. In a pooled row the count is the
effective number of tasks, (sum of weights) squared over the sum of squared weights, as `evaluation.weighted_share`
has it.

**Upper envelope.** As `legacy.upper_envelope` has it: round the points to 12 decimals, drop a point if another one
costs no more and is no worse, and drop a point that lies on or under the line between two others. Seven points at
most, so it is a join of the points with themselves and no loop. The quality at a budget is the line between the two
points around it, flat after the last point, and empty below the first.

## 5. Tests

**On every model.** Its key is unique and not null. Where the key has several columns, the model carries them joined
as one text key, and a generic test of this project checks the columns together.

**Relationships.** Every answer has its task, arm and run in the dimensions. Every bank answer, verdict and public-test
run has its task. Every public-test run has its answer. Every spend row has its run. Every arm of a menu is an arm.

**Accepted values.** Family, split, prompt, outcome, stop reason, mode, gate, menu, workload.

**Singular tests, the rules of the harness.**

1. An answer sent as a batch is billed at half its list price, and any other at the full price.
2. The list cost of an answer equals its tokens times the prices of its model. The files hold ten digits, so the
   tolerance is 1e-9 of the value.
3. A refusal and a cut-off score 0.
4. A refusal has the stop reason `refusal`, a cut-off has `max_tokens`, and no other answer has either.
5. Every task of the main tables has exactly one answer from every arm of its menu.
6. The spend tables add up to the answers: for every run, arm and family, the billed dollars of the chunks equal the
   billed dollars of the answers, and the requests equal the attempts. The judge's chunks equal the verdicts.
7. Every landed row of a score file is in `fct_answers`, once.
8. Thinking tokens are never more than output tokens.
9. No gate billed more than its cap.
10. Every column of every mart has a description.

**Contracts** on every mart: the names and types of its columns are fixed, and the build fails if a model drifts.

**Unit tests** on made-up rows: the upper envelope (a dominated point, a point under a line, two points of the same
cost), the quality at a budget (below the first point, between two, after the last), the Wilson interval (8 right of
10, none right, all right), and the pooled weight.

**The linter.** `sqlfluff` with its dbt templater, if it works with this dbt line. If it does not, the report says so
and it is left out.

**In `make test`.** A pytest lands the files into a temporary database, builds, and runs every dbt test. It also runs
Step 4: it lands Gates 2A and 2B and builds, lands Gate 2C and builds again, then builds everything from nothing into
a second file, and checks that every mart is the same, row for row.

## 6. Parity checks

Each check rebuilds a table of a report from the marts in SQL and compares it with the results file, at a relative
tolerance of 1e-9. The queries are in `warehouse/analyses/parity/`. If a mart disagrees with a report, neither is
tuned. The cause is found and reported.

**Which tables.** Every table of the three gate reports is generated from a results file, and
`docs/live/NUMBERS.md` holds all of them, 105 sections. A registry in the test names every section and says either
which check rebuilds it or why it is not a plain count, mean, or sum. The test fails if a section of the page is
missing from the registry. So "every table" is checked, not claimed.

Plain here means: a count of rows, a sum, a mean, and what follows from them by a formula (a share, a ratio, a Wilson
interval, a difference of means). Not plain: a median or another quantile, a bootstrap interval, a number from a split
into fitted and held-out tasks, a price from a linear program, a fitted model, a projection, a number read from the
git-ignored store, and a finding about the text of a task. In a mixed table the plain columns are rebuilt and the
others are named.

| Check | What is rebuilt | Sections of `NUMBERS.md` | It must equal |
|---|---|---|---|
| P01 | Rows of `fct_answers` per file and per run | | Row counts of the three score files |
| P02 | Tasks, arms and runs | | The task list and the config |
| P03 | Arm summary, five arms | Single arms: Pooled, MMLU-Pro, LiveCodeBench | `live/evaluation` `single_arms` |
| P04 | Arm summary, seven arms | Seven arms on the same tasks: Pooled, MMLU-Pro, LiveCodeBench | `live/effort` `arms` |
| P05 | Arm by category | Quality by category (both gates), List cost per task by category | `live/effort` and `live/evaluation` `by_category` |
| P06 | Effort steps | Every effort step of every model, Each new arm against `opus-xhigh` | `live/effort` `steps`, `against_reference`, without the bootstrap interval |
| P07 | The best mix | | `legacy.upper_envelope` and `q_at_cost` on all tasks, both menus, three workloads, five budgets |
| P08 | Arm pairs | | A count in Python on the same rows |
| P09 | Two answers | Run-to-run noise (three tables) | `live/pilot`, `live/evaluation`, `live/effort` `noise` |
| P10 | Refusals | Refused answers by prompt, Refused in block 1 by subject, The two arms that left the menu, Refused coding answers with and without thinking, Refused and cut-off answers of the new arms | `live/evaluation` `refusals`, `retired_arms`, `refused_without_thinking`, `live/refusal_check` `block_1_by_category`, `live/effort` `refusals` |
| P11 | Spend | Spend, Spend of Gate 2B, Spend of Gate 2C | `spend` of the three results files, and the three ledger totals |
| P12 | The plan in use | | `analysis.plan` on all tasks: quality, cost, and the shares |
| P13 | The pilot's arms | Pilot: LiveCodeBench, MMLU-Pro. Every arm on only the tasks that `opus-med` answered | `live/pilot` `results`, `same_tasks_as_extra_arm`: counts, shares and means |
| P14 | Calibration tasks | Calibration tasks, all five arms. The new arms on the calibration tasks | `calibration` of both files: counts, shares and means |
| P15 | Both prompts | The same calibration questions under both prompts | `live/evaluation` `prompts` |
| P16 | More effort, Gate 2B | More effort inside one model | `live/evaluation` `effort` |
| P17 | The token limit | What the token limit took | `live/evaluation` `token_limit` |
| P18 | The bank's models | The bank's five models on the same tasks (both gates) | `live/pilot` `bank`, `live/evaluation` `single_arms` |
| P19 | Our graders against the bank's | Graders, Our graders on the bank's answers | `live/grader_parity` |
| P20 | The judge | The judge check | `live/judge_check` `confusion` |
| P21 | The public tests | The public tests on the probes' code | The same count in Python on the file |
| P22 | Shared mistakes | Mistakes that the arms share | `live/pilot` `shared_misses` |
| P23 | The probe asked twice | Asking the probe twice | `live/escalation` `asked_twice` |

P01 to P12 are the checks that the gate names. P13 to P23 are the other plain tables of the reports.

**Not plain, and why.** These stay in Python. The registry lists each section.

| Reason | Sections |
|---|---|
| Held-out splits, routers, gains, savings | The headline, every frontier, cold start, gain by menu, more arms, the oracle on one and two samples, gain by graded tasks, planned against delivered, sensitivity, the three numbers, menu difference, routers against the best mix, the saving at equal quality, every table of the escalation router |
| A price from a linear program | The shadow price of the budget (three tables) |
| A projection | Projected bill, sample sizes, recommended plan, the stop rule, the money rule (two tables), half the width of the interval |
| Medians and other quantiles | Latency, tasks by the probe's thinking length (two tables) |
| Not in git, or about the text of a task | Tasks where the benchmark is wrong, refused since the new prompt task by task |
| Flags of checks, not counts of answers | Checks of the run and of the analysis (two tables) |

## 7. Naming rules

- Layers by prefix: `stg_` staging, `int_` intermediate, `fct_` a fact with one row per event, `dim_` a dimension,
  `mart_` a table of a report. Seeds are `seed_`.
- snake_case. A table of many things is plural (`fct_answers`, `dim_tasks`).
- The same thing has the same name everywhere: `task_id`, `arm`, `run`, `sample_index`, `family`, `category`,
  `split`, `prompt`, `gate`, `menu`, `workload`, `budget_share`.
- A key of one column ends in `_id`. A key of several columns is also carried as one text column, `<thing>_id`.
- Dollars end in `_usd`. A share between 0 and 1 ends in `_share`. A count is a plural noun (`tasks`, `answers`,
  `refusals`). A true or false starts with `is_` or `has_`. A day ends in `_on`, a moment in `_at`.
- A number fitted and scored on the same tasks carries `in_sample` in its name.
- Columns that the loader adds start with an underscore.

## 8. SQL that can move

Gate 3B runs this project on Databricks and on Snowflake. So the models use standard SQL and dbt's cross-database
macros, and each thing that may differ is behind one macro of this project, in `warehouse/macros/`:

- the type of a number with a fraction, of a whole number, of text, of a moment,
- text to a moment in UTC, and a moment to its day,
- text to true or false,
- the Wilson interval,
- the schema name of a layer.

Not used, because not every engine has them: `filter (where ...)` on an aggregate, `qualify`, a recursive query,
DuckDB's list and struct types, `read_csv` inside a model, and division of two whole numbers without a cast.

## 9. What stays in Python

The loader, the seed writer, and the plan table. Every router, every held-out split, every bootstrap interval, every
linear program. The warehouse reads what they wrote and changes none of it.
