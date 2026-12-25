# Gate 3A: the warehouse on DuckDB, with dbt

You are working for Shauryaditya Singh on the Tollgate project. Read `BRIEF.md` in this same folder in full before doing anything. It was updated on Dec 25, 2026, after Gate 2C. Its standing rules apply to this whole session.

Then read these in the repo at `~/projects/tollgate`: `docs/gates/GATE-2C-REPORT.md`, `docs/live/SCHEMA.md`, `configs/live.toml`, and in `src/tollgate/live/` the files `tables.py`, `export.py`, `analysis.py`, `routing.py`, and `effort.py`. Skim `docs/live/NUMBERS.md`. This gate reads what they wrote and changes none of it.

## Goal

The measuring is done for now. Three gates left 46,600 graded answers in CSV files, and every number of the reports comes out of a Python script. This gate turns those records into a small warehouse: raw tables, staged tables, and marts that anyone can query in SQL. It is built and tested with dbt on DuckDB.

One sentence must be true at the end, and a test must prove it: **every table of the reports that is a plain count, mean, or sum can be rebuilt from the marts in SQL, to the last digit.**

This gate sends no request, spends nothing, and creates no account. Gate 3B will run the same dbt project on Databricks and on Snowflake, so write this one to be moved. Stop when it is finished. Do not start Gate 3B.

## What the review of Gate 2C found

An independent check on Dec 25, from the files in git on a second machine:

- Commit `d62fd4f`, pushed, clean. 113 commits, all by Shaurya, no attribution line, no key in history, no data file tracked, EE 608 paths untouched since the tag. Lint clean. 567 tests pass there and 3 skip.
- Ledger: Gate 2C $32.4858 for 12,028 requests, nothing open. December stands at $82.20.
- The seven-arm table rebuilds from `results/live/eval_scores.csv`: 34,769 main rows, 4,967 tasks by 7 arms, no duplicate, no missing cell. `opus-low` 93.08% at 68.1% of the cost of `opus-xhigh`, `opus-med` 93.34% at 71.1%.
- Derived again with separate code and other seeds: the new arms against `opus-xhigh` at -0.83 [-1.23, -0.43] and -0.58 [-0.96, -0.19]. The category router on `wide` at +1.58 points at 25%, with 90.18% right and a saving of 35.6% at equal quality. On `claude5` +0.69 and 18.8%. All of it matches the report as far as other seeds allow.
- The sizing fix of `b169217` is right. It shrinks a part until the ledger accepts it, and the cap rule is untouched.

Gate 2C stands. The report says plainly what is shown and what is not, and nothing in it needs a correction.

## Answers to your open questions

1. **The menu.** The later gates serve `wide`. `claude5` stays as the record of Gate 2B.
2. **The reference.** Budgets stay shares of the cost of `opus-xhigh`.
3. **`opus-high`.** Not bought.
4. **Asking the probe twice.** No planned test now. It stays an open idea.
5. **Second answers for every task.** Not bought.
6. **The guarantee.** It stays as reported.
7. **"Within one point" for `opus-med`.** It stays open. Say it as the report says it.
8. **Envelope or fixed price.** Quote the envelope score when routers are compared, as Gate 2B did. A service has to use one fixed price, so the API gate takes the fixed-price table. The report has both, and that is enough.

## Decisions for this gate

- **The tool.** dbt on DuckDB. dbt has two lines now. On Dec 25 PyPI shows dbt Core 1.12, the Python engine, and dbt's docs show a v2 from September whose DuckDB connection is still marked beta. Read the docs again today. Use dbt Core 1.12 with `dbt-duckdb`, unless DuckDB on v2 has left beta and v2 also supports Databricks and Snowflake. Either way, write nothing that the other line rejects, and fix every deprecation warning. Pin every version. Put the choice and its reason on the design page.
- **Its own environment if needed.** If dbt cannot be installed beside the existing pins without moving one, give the warehouse its own locked environment under `warehouse/` and say so. Do not move a pin of the analysis for it.
- **The sources are the files in git.** Nothing else. That means the score tables, the spend tables, the task list, the flags, the prompt fingerprints, the public tests, the judge's verdicts, the bank's scores, and the config. Not the git-ignored store, not a prompt, not an answer, not the text of a task. RouterBench stays out. So the warehouse rebuilds from a fresh clone on any machine.
- **Land first, then transform.** A raw table holds a file as it is, every column as text, plus the file's name, its hash, the row number, and the load time. All typing, renaming, and cleaning happens in dbt.
- **The database** is `warehouse/tollgate.duckdb`, git-ignored.
- **SQL that can move.** Standard SQL and dbt's cross-database macros. A function that only DuckDB has goes behind a macro of this project, so that Gate 3B has one place to change.
- **What a mart may claim.** A mart describes the answers that exist. No mart reports a router's gain. That needs held-out splits and stays in Python. A number that is fitted and scored on the same tasks is named "in sample" in its column name and its description.

## Step 0. Setup

1. Search the knowledge graph for `Tollgate`, as the brief says.
2. Copy the updated `BRIEF.md` to `docs/BRIEF.md` and this file to `docs/gates/GATE-3A-PROMPT.md`.
3. `make test` must pass in full before you change anything.
4. Decide the dbt line as above, install it pinned, and record the versions.

## Step 1. The design page, before the first model

Write `docs/warehouse/DESIGN.md` and commit it before any model exists.

- Every source: what one row is, and its key.
- Every model: its layer, what one row is, its key, how it is materialized, and which report table it must equal, if any.
- The list of tests and the list of parity checks of Step 5.
- The naming rules.

What changes later is listed in the report with its reason.

## Step 2. Landing

A small loader in `src/tollgate/warehouse/`.

- It lands each committed table as described above. Loading the same file twice changes nothing.
- It can stop after a named gate, so that a test can land Gates 2A and 2B first and Gate 2C later.
- The arms, the runs, the prices, and the caps come out of `configs/live.toml` through a script, as small CSV files that dbt loads as seeds. They are never typed by hand, and a test checks that they equal the config.
- One more small table from Python: the plan that the category router makes when it is fitted on all tasks, for each budget and both menus. One row says which share of a category goes to which arm. It comes from the existing routing code, not from new math.

## Step 3. The dbt project

It lives in `warehouse/`. Three layers.

- **Staging.** One view per source. It renames and casts, and does nothing else.
- **Intermediate.** The rules that the reports share: which rows count for the main tables, the cost of an answer recomputed from its tokens and the prices, and the weights of the pooled workload.
- **Marts.** Tables. At least these:

| Mart | One row is | It must equal |
|---|---|---|
| The answers | One graded answer, with keys to its task, arm, and run. Built incrementally | The row counts of the score tables |
| Tasks, arms, runs | One task, one arm, one run. Dimensions | The task list, the config |
| Arm summary | An arm in a family or pooled, on a menu: answers, share right with its Wilson interval, mean list cost, mean tokens, refusals, cut-offs | The five-arm table of Gate 2B and the seven-arm table of Gate 2C |
| Arm by category | An arm in a category: mean quality and mean cost. This is the table the router is fitted on | `live/effort` `by_category` |
| Effort steps | One step up in effort of one model: added quality, added cost, cost of one more right answer | `live/effort` `steps` |
| The best mix | A point of the upper envelope of the single arms, per menu and workload, and its quality at each budget, on all tasks | The same from the existing Python function on all tasks |
| Arm pairs | Two arms: how often both are right, one is, neither is | A check in Python on the same rows |
| Two answers | An arm: how often its two answers to one task differ in right and wrong | The noise tables of Gates 2B and 2C |
| Refusals | A day, an arm, and a prompt: requests and refusals | The refusal counts of the reports |
| Spend | A gate, a run, an arm, and a day: projected, worst case, billed | The ledger totals: $7.4801, $42.2367, $32.4858 |
| The plan in use | A budget, a menu, and a category: where the plan sends it, and the quality and cost that gives on all tasks, in sample | The same from the routing code |

- **Tests.** Every model has its key tested as unique and not null. Foreign keys are tested as relationships. Columns with a fixed set of values are tested against it. Singular tests hold the rules of the harness: a batch answer is billed at half its list price, a cost equals tokens times price, a refusal and a cut-off score 0, every main task has one answer per arm of its menu, and the spend tables add up to the answers.
- **Contracts** on every mart, so a changed column fails the build.
- **Unit tests** in dbt for the two hardest pieces of SQL, the upper envelope and the Wilson interval, on tiny made-up inputs with known answers.
- **Descriptions** for every model and every column. A test fails when a mart column has none.
- **A linter for the SQL** (sqlfluff with its dbt templater) if it works with the chosen dbt line. If it does not, say so and leave it out.

## Step 4. Incremental equals full

Land Gates 2A and 2B and build. Land Gate 2C and build again, incrementally. Then build everything from nothing into a second file. Every mart must be equal in both files, row for row. This runs as a test.

## Step 5. Parity with the reports

A pytest builds the whole warehouse in a temporary file, runs every dbt test, and compares the marts with the results files, with a relative tolerance of 1e-9. The table in Step 3 says what each mart must equal. `make test` runs it.

If a mart disagrees with a report, do not tune either until they match. Find the cause and report it. If the report is wrong, say so and change nothing in it.

## Step 6. Questions answered in SQL

Eight to ten questions that someone who pays the bill would ask, each as one readable query under `warehouse/analyses/`, with common table expressions and window functions where they fit. A script runs them and writes `docs/warehouse/QUESTIONS.md` with each question, its query, and its result. For example:

1. What does one right answer cost on each arm, by category?
2. In which categories does Opus buy the most per dollar over Haiku, and in which almost nothing?
3. How often is the cheapest arm right where the dearest is wrong?
4. Which tasks does every arm get wrong, by category, and how many of them are flagged?
5. Refusals by day and prompt. The query should show Dec 23 without being told about it.
6. How far was each run's projection from its bill?
7. The running total of spend over time, per gate, against its cap.
8. For a million requests a month with this mix of work: the bill with everything on `opus-xhigh`, with everything on `opus-med`, with the best mix at 25%, and with the category plan at 25%, in sample.
9. How do accuracy and cost move with the length of the cheap arm's thinking, by tenth?

## Step 7. Pages and finish

1. Makefile targets that send nothing: `make warehouse` lands, builds, and tests. `make warehouse-docs` builds dbt's documentation page with the lineage graph and serves it on this machine.
2. `docs/gates/GATE-3A-REPORT.md`: what was built, the parity table with every check and its result, deviations, problems, open questions. Say what Gate 3B has to change to run on Databricks and Snowflake, as a list.
3. `docs/walkthroughs/GATE-3A-WALKTHROUGH.md`, at beginner level: what a warehouse is, why raw data is landed before it is cleaned, what "one row is" means and why it matters, facts and dimensions, staging and marts, and what dbt does with a model, a source, a seed, a test, a contract, a unit test, and an incremental build. What DuckDB is, and what will differ on Databricks and Snowflake. Likely interview questions with short answers.
4. In the walkthrough, **five queries for Shaurya to type himself** against the DuckDB file, from a plain count to a window function, each with what he should see.
5. A "run it yourself" list of at most three commands.
6. A short warehouse section in the README.
7. Store the durable facts on the `Tollgate` entity. Commit, push, and stop.

## Not in this gate

No request, no spend, no account, no cloud. No change to a results file, a figure, or a number of an earlier gate. No change to the harness, the graders, or the prompts. No router gain computed in SQL. No scheduler, no service, no dashboard, no CI workflow. No public release of anything.

## Owner setup

None. This gate needs no Console change, no Docker, and no drive.
