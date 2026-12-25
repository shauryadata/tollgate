# Gate 3A report: the warehouse

Gate 3A turns the 17 small tables that Gates 2A, 2B and 2C left in git into a warehouse that anyone can query in SQL. It is built and tested with dbt on DuckDB. It sent no request, spent nothing, created no account, and changed no results file, figure, or number of an earlier gate.

One sentence had to be true at the end, with a test to prove it:

> every table of the reports that is a plain count, mean, or sum can be rebuilt from the marts in SQL, to the last digit.

It is true, with one thing to know about "the last digit".

- **23 of 23 parity checks are equal.** They run 36 queries on the marts and compare 7,533 values in 949 rows with the results files of the earlier gates. Every count, text, and true or false is the same. Every number is equal at the gate's tolerance, a relative 1e-9.
- **The largest difference is 5.9e-14**, in the run that wrote the numbers page. A mean is a sum of floating-point numbers, and the engine does not add in a fixed order, so the last one or two of sixteen digits can move. See "The build in two steps" below. No count differs anywhere.
- **"Every table" is checked and not claimed.** `docs/live/NUMBERS.md` has 105 sections. A registry names each one. 38 are rebuilt by a check, 11 of them in part. The other 67 are not a plain count, mean, or sum, and the registry says why. A test fails if the page gets a section that the registry does not name.
- **No mart disagreed with a report.** Three checks failed on their first run. In all three the cause was in this gate's code or in how two zeros were compared, and no report number was involved. See "Problems hit".

Every number in this report is in `docs/warehouse/NUMBERS.md`, which is written from the files in `results/warehouse/`. Where a number moves from run to run, this report says so.

## What was built

| What | Where | Count |
|---|---|---|
| The design page, written and frozen before the first model | `docs/warehouse/DESIGN.md` | |
| The loader: raw tables, every column as text, with file, hash, row number, and load time | `src/tollgate/warehouse/land.py` | 17 raw tables, 87,008 rows |
| Seeds, written from `configs/live.toml` and the constants of the analysis by a script | `src/tollgate/warehouse/seeds.py`, `warehouse/seeds/` | 10 |
| The plan table, written from the routing code | `src/tollgate/warehouse/plan.py`, `results/warehouse/category_plan.csv` | 178 rows |
| Staging models, one per raw table | `warehouse/models/staging/` | 17 views |
| Intermediate models, the rules of the analysis | `warehouse/models/intermediate/` | 8 views |
| Marts: 5 facts, 4 dimensions, 10 tables of the reports | `warehouse/models/marts/` | 19 tables, one incremental |
| Contracts on every mart, and a description for every column | `warehouse/models/marts/*.yml` | 19 of 19 marts, 253 of 253 columns |
| Data tests | the YAML files and `warehouse/tests/` | 258, of which 12 are singular tests |
| dbt unit tests | `warehouse/models/*/unit_tests.yml` | 4 |
| Macros: types, casts, the Wilson interval, the columns of a report | `warehouse/macros/` | 27 |
| Parity queries | `warehouse/analyses/parity/` | 36 queries in 23 checks |
| Questions of someone who pays the bill | `warehouse/analyses/questions/`, `docs/warehouse/QUESTIONS.md` | 10 |
| First queries for the walkthrough | `warehouse/analyses/first_queries/` | 5 |
| The numbers page of this gate | `docs/warehouse/NUMBERS.md` | |
| The pytest of the warehouse | `tests/test_warehouse.py` | 40 tests |

One `dbt build` runs 316 nodes: 10 seeds, 44 models, 258 data tests, and 4 unit tests. All pass.

**The tool.** dbt Core 1.12.8 with `dbt-duckdb` 1.12.0 on DuckDB 2.0.1, and `sqlfluff` 4.6.1 with its dbt templater. Every version is pinned in `warehouse/pyproject.toml` and locked in `warehouse/uv.lock`. dbt has its own environment in `warehouse/.venv`, because it cannot be installed beside the pins of the analysis. No pin of the analysis moved. The design page gives the reason for staying on the 1.x line. The project is written so that the v2 line accepts it: every dbt call runs with `--warn-error`, no deprecation warning is left, and `dbt parse --use-v2-parser` passes.

**The layers.** A raw table holds a file as it is. A staging model renames, turns empty text into null, and casts. The intermediate models hold the rules: which answers count, the cost from tokens and prices, the pooled weight of a task, the pairs of first and second answers. The marts are what people query.

**The facts and dimensions.**

| Mart | One row is | Rows |
|---|---|---|
| `fct_answers` | One graded answer: a task, an arm, a run, a sample | 46,662 |
| `fct_bank_answers` | One stored answer of a model of the bank to a task in use | 25,915 |
| `fct_judge_verdicts` | One answer read by the judge | 600 |
| `fct_public_test_runs` | The code of one probe answer on the public tests | 2,510 |
| `fct_spend` | A gate, a run, an arm, and a day of spend | 70 |
| `dim_tasks` | One task in use | 5,183 |
| `dim_arms` | One arm: model, effort, prices | 9 |
| `dim_runs` | One run: gate, mode, whether it counts | 18 |
| `dim_menu_arms` | One arm of one menu | 12 |

**What a mart may claim.** A mart describes the answers that exist. No mart reports a router's gain, and a test checks that no mart column is named for one. The one plan in the warehouse, `mart_plan_in_use`, is fitted and scored on the same tasks. Its two result columns are `quality_in_sample_share` and `list_cost_in_sample_usd`, and their descriptions say so. The best mix is drawn on all tasks, and its description says so.

**SQL that can move.** No type is named in a model. Types, casts, the division, and the count of rows that meet a condition are macros in `warehouse/macros/engine.sql`. The models use no `filter (where)`, no `qualify`, and no recursive query.

## Parity: every check and its result

The pytest builds the whole warehouse in a temporary file, runs every dbt test, and runs these checks. `make test` runs it. A count, a text, and a true or false must be the same. A number may differ by a relative 1e-9.

| Check | What is rebuilt | It must equal | Queries | Rows | Values | Result |
|---|---|---|---|---|---|---|
| P01 | Rows of the answers fact per file and run | the row counts of the three score files | `p01_answers_per_file_and_run` | 17 | 17 | equal |
| P02 | Tasks, arms and runs | the task list and the config | `p02_tasks_arms_and_runs` | 10 | 10 | equal |
| P03 | Arm summary, five arms | live/evaluation single_arms | `p03_five_arms` | 15 | 240 | equal |
| P04 | Arm summary, seven arms | live/effort arms | `p04_seven_arms` | 21 | 483 | equal |
| P05 | Arm by category | live/effort and live/evaluation by_category | `p05_arm_by_category` | 204 | 1,224 | equal |
| P06 | Effort steps | live/effort steps and against_reference, without the bootstrap interval | `p06_effort_steps` | 18 | 126 | equal |
| P07 | The best mix | the routing code's upper envelope and its quality at five budgets, on all tasks | `p07a_best_mix_points`, `p07b_best_mix_budgets` | 58 | 144 | equal |
| P08 | Arm pairs | a count in Python on the same table | `p08_arm_pairs` | 63 | 315 | equal |
| P09 | Two answers | noise of live/pilot, live/evaluation and live/effort | `p09_two_answers` | 19 | 177 | equal |
| P10 | Refusals | live/evaluation refusals, retired_arms, refused_without_thinking, live/refusal_check block_1_by_category, live/effort refusals | `p10a_refused_by_prompt`, `p10b_refused_in_block_1`, `p10c_retired_arms`, `p10d_refused_coding_by_thinking`, `p10e_new_arms_by_run` | 140 | 578 | equal |
| P11 | Spend | spend of live/pilot, live/evaluation and live/effort, and the three ledger totals | `p11a_spend_by_run`, `p11b_spend_by_gate`, `p11c_ledger_totals` | 24 | 93 | equal |
| P12 | The plan in use | analysis.plan on all tasks: quality, cost and shares, in sample | `p12a_plan_totals`, `p12b_plan_shares` | 180 | 870 | equal |
| P13 | The pilot's arms | live/pilot results and same_tasks_as_extra_arm: counts, shares and means | `p13a_pilot_arms`, `p13b_pilot_same_tasks` | 42 | 1,836 | equal |
| P14 | Calibration tasks | calibration of live/evaluation and live/effort: counts, shares and means | `p14_calibration` | 14 | 602 | equal |
| P15 | Both prompts | live/evaluation prompts | `p15a_both_prompts`, `p15b_both_prompts_paired` | 15 | 165 | equal |
| P16 | More effort, Gate 2B | live/evaluation effort | `p16_more_effort_gate_2b` | 4 | 108 | equal |
| P17 | The token limit | live/evaluation token_limit | `p17_token_limit` | 10 | 80 | equal |
| P18 | The bank's models | live/pilot bank, and the bank's rows of live/evaluation single_arms | `p18a_bank_models_pilot`, `p18b_bank_models_evaluation` | 40 | 355 | equal |
| P19 | Our graders against the bank's | live/grader_parity: answers graded, cut-off answers, and the same score with the cut-off rule | `p19a_graders_on_the_bank`, `p19b_multiple_choice_graded` | 7 | 18 | equal |
| P20 | The judge | live/judge_check confusion | `p20_judge` | 4 | 4 | equal |
| P21 | The public tests | the same count in Python on the file | `p21_public_tests` | 8 | 40 | equal |
| P22 | Shared mistakes | live/pilot shared_misses | `p22_shared_mistakes` | 12 | 12 | equal |
| P23 | The probe asked twice | live/escalation asked_twice | `p23a_probe_asked_twice`, `p23b_probe_asked_twice_by_arm` | 24 | 36 | equal |

23 of 23 checks are equal, on 7,533 values of 949 rows. `docs/warehouse/NUMBERS.md` has the same table with the largest difference of each check.

**One rule was added after its first result was known.** An exact 0 on one side and a number under 1e-15 on the other count as the same. A report holds 5.4e-20 where the warehouse has an exact 0, as the lower end of the Wilson interval of a share of 0. A relative tolerance cannot compare a number with 0. The rule applies only when one side is exactly 0.

**Checks P13 to P23 are mine.** The gate names the tables of P01 to P12. The design page added the other plain tables of the reports before any model existed.

### Every section of the numbers page

| What the warehouse does with a section | Sections |
|---|---|
| Rebuilt by a parity check | 38, of which 11 in part |
| Not plain: held-out tasks, a router, or a fitted model. Such a number is a gain or a saving | 50 |
| Not plain: a projection or a rule about money or sample size | 7 |
| Not plain: a median or another quantile | 3 |
| Not plain: a price from a linear program | 3 |
| Not plain: about single tasks and their text, or read from the store that is not in git | 2 |
| Not plain: yes and no of checks, no count of answers | 2 |
| All | 105 |

`docs/warehouse/NUMBERS.md` lists all 105 with the check or the reason, and for the 11 mixed tables what is left out. In most of them that is a median, a 95th percentile, or a bootstrap interval beside the counts and means.

Five checks have no section on that page: P01 and P02 check the warehouse itself, and P07, P08 and P12 rebuild tables that the reports do not print (the best mix on all tasks, how often two arms are right on the same task, the plan on all tasks).

## The build in two steps

The gate asks: land Gates 2A and 2B and build, land Gate 2C and build incrementally, build from nothing into a second file, and show that every mart is equal row for row.

| Step | Rows landed | Answers in `fct_answers` |
|---|---|---|
| Gates 2A and 2B | 72,159 | 34,634 |
| Gate 2C | 14,849 | 46,662 |
| Either one a second time | 0 | unchanged |

The second build takes only the new rows. The test reads that from the SQL that dbt ran and from the load times in the fact.

| Mart | Rows | Values | It must be | Result |
|---|---|---|---|---|
| `dim_arms` | 9 | 99 | the same in every value | same |
| `dim_menu_arms` | 12 | 60 | the same in every value | same |
| `dim_runs` | 18 | 180 | the same in every value | same |
| `dim_tasks` | 5,183 | 62,196 | the same in every value | same |
| `fct_answers` | 46,662 | 1,773,156 | the same in every value | same |
| `fct_bank_answers` | 25,915 | 362,810 | the same in every value | same |
| `fct_judge_verdicts` | 600 | 8,400 | the same in every value | same |
| `fct_public_test_runs` | 2,510 | 27,610 | the same in every value | same |
| `fct_spend` | 70 | 700 | the same in every value | same |
| `mart_arm_by_category` | 119 | 1,190 | within 1e-09 | same |
| `mart_arm_pairs` | 63 | 567 | within 1e-09 | same |
| `mart_arm_summary` | 36 | 828 | within 1e-09 | same |
| `mart_best_mix_budgets` | 30 | 270 | within 1e-09 | same |
| `mart_best_mix_points` | 28 | 196 | within 1e-09 | same |
| `mart_effort_steps` | 18 | 270 | within 1e-09 | same |
| `mart_plan_in_use` | 170 | 2,380 | within 1e-09 | same |
| `mart_refusals` | 122 | 1,952 | within 1e-09 | same |
| `mart_spend_by_run` | 18 | 216 | within 1e-09 | same |
| `mart_two_answers` | 19 | 228 | within 1e-09 | same |

19 of 19 marts pass, on 2,243,308 values of 81,602 rows.

**What "equal" means here, and why.** The 9 facts and dimensions are the same in every value. The 10 tables of the reports are the same in every key, text, and count, and their means are equal at 1e-9. Some means differ in the last digits: 578 values in the run that wrote the page, the largest by a relative 1.2e-13.

That is not the incremental build. I checked three things.

1. The fact is the same in every value, so both builds add up the same rows.
2. The same rows of one file, added in three orders, give three different last digits. A sum of floating-point numbers depends on the order, and DuckDB adds on several threads in an order that is not fixed.
3. **The control.** Two builds from nothing, with no incremental step at all, differ the same way: 574 values in that run, the largest by 2.3e-14.

So the test demands the same value where nothing is summed, and the gate's own tolerance where a sum is involved. This split was made after the first comparison was known, and the numbers page says so too. The counts of differing values move a little from run to run. The load time of a row is not compared, because two loads have two times.

This step also found a real fault in one of my models. See "Problems hit", number 1.

## The ten questions

`docs/warehouse/QUESTIONS.md` has each query and its answer. The page is written by a script from `results/warehouse/questions.json`. Every query reads marts only, and each uses a named first step or a window function.

1. What does one right answer cost at list price, by arm and category?
2. In which categories does Opus at its highest effort buy the most right answers per dollar over Haiku?
3. How often is a cheaper arm right where the dearest arm is wrong, and the other way round?
4. Which tasks does every arm get wrong, and how many of them carry a flag?
5. On which day, and under which prompt, did the models refuse to answer?
6. How close was the projection made before each run to the bill?
7. How did each gate's spend run up against its cap, day by day?
8. What would a million requests a month cost, and how many would be right, under four ways to serve them?
9. Does the cheap arm's own thinking length say when the dear arm is worth its price?
10. Inside one model, what does a step up in effort cost for each right answer it adds?

Question 8 uses the plan that is fitted and scored on the same tasks, and its rows are labeled "in sample". None of the ten is a result of the project. They show what the marts can answer.

## Tests

`make test`: 610 passed, none skipped, and ruff is clean. Before this gate it was 570. The 40 new tests are in `tests/test_warehouse.py`. They build the warehouse once in a temporary folder and check:

- **dbt's own tests.** Every one of the 258 data tests and 4 unit tests passes, on 44 models and 10 seeds.
- **The rules of the gate.** Every mart has an enforced contract. No mart reports a gain, and the plan's results are named in sample. Parity queries and questions read marts only. The database is not in git, and dbt's usage statistics are off.
- **Parity.** One test per check, 23 in all, and the registry of the 105 sections.
- **The two builds.** The second build takes only the new rows, and the two ways give the same marts.
- **The loader.** It stops after a named gate, loads nothing twice, and loads a changed file again whole.
- **Seeds and the plan.** The seeds equal the config and the code. The plan table equals what the routing code gives.
- **The pages.** The questions page, the numbers page, the two tables of this report, and the five queries of the walkthrough equal what the warehouse gives.

One unit test was checked by breaking it: with the last digit of an expected Wilson bound changed, `dbt test` failed, and with the digit restored it passed.

`make warehouse` on the real file lands 87,008 rows, builds, runs every test, lints the SQL with no finding, and runs the parity checks. `make warehouse-docs` writes dbt's pages. I opened them in a browser and looked at a model's page and at the lineage graph.

## Deviations

From the prompt:

1. **The design page was not committed before the first model.** It was written first, and I recorded its hash before any model file existed: sha256 `20b2b6b54d24c5b559295147ee62589ce84f0e377f111fb918aa04533d171863`, on 2026-12-25 at 17:50 UTC. The command that would commit and push it was refused by the permission check of my session, and I did not go around the check. So nothing of this gate was committed while it was built. The page is the first commit of the gate, with the frozen text, and `shasum -a 256 docs/warehouse/DESIGN.md` gives the hash above. Git cannot show that it came first. You have my record and this note.
2. **"Row for row" holds in every value for facts and dimensions, and at 1e-9 for the tables of the reports.** See "The build in two steps".
3. **The first of the two steps runs `dbt seed` and `dbt run`, and no tests.** dbt's tests describe the whole of the data, and Gate 2C's rows are not landed yet at that point. I did not check which of them would fail on a part of it. Every test runs after the second step and on the build from nothing.
4. **dbt v2 was not run.** The gate allows v2 only if DuckDB on v2 has left beta. The design page has what I found: the v2 package is classed as beta and comes under a proprietary agreement, and the open-source `dbt-oss` is classed as alpha. I ran neither. `dbt parse --use-v2-parser` passes on the 1.12 line.
5. **`requirements.txt` was not exported again**, so it does not list `duckdb`. An export rewrote 238 lines of it for one added package. `uv.lock` holds the environment, and `make setup` reads it.
6. **Added beyond the prompt:** `make warehouse-report` (writes the results files and pages of this gate), `make warehouse-sql` (a read-only prompt for SQL), `docs/warehouse/NUMBERS.md`, the four marts and the checks P13 to P23 that the design page names, and the five first queries as files with a test. `make setup` now also installs dbt's environment.

From the design page. It is frozen, so these are listed here and the page is unchanged:

7. **`mart_refusals` has the run in its grain.** The page says day, family, prompt, arm. The reports count refusals by run, so the run had to be on the row.
8. **12 singular tests, not 10.** Added: the calibration export of the bank agrees with the bank's scores, and the shares of the plan add up to one.
9. **`fct_bank_answers` is built from `bank_scores` alone.** `pilot_bank` holds a part of the same rows as Gate 2A exported them. It is staged and tested against the fact, and not added to it.
10. **P19 rebuilds less than the page says.** See open question 3.
11. **The registry is a module, `src/tollgate/warehouse/sections.py`, and not a part of the test.** The numbers page prints it, and the test checks it against the live page.
12. **Two parity queries read the pooled weight of a category from `mart_plan_in_use`**, in P12 and P18. A parity query may read marts only, and the weights are an intermediate model.
13. **P16, P17 and one query of P23 add up `fct_answers` directly.** No report mart holds those rows, and the fact is a mart.
14. **The linter leaves out two of its rules**, ST06 and AM04. `warehouse/.sqlfluff` says why for each.
15. **The unit tests compare numbers exactly.** dbt's unit tests have no tolerance. That works on DuckDB and is a point for Gate 3B.

Changed or added after a result was known, and marked as such where it appears: the rule for an exact 0 in the parity checks, the split of the two-build comparison into "same in every value" and "within 1e-9", the control build, the second query of P19, and the fix of `mart_best_mix_budgets` below.

## Problems hit

1. **The two builds gave different text in `mart_best_mix_budgets` at a budget of 100%.** One build said "between `opus-med` and `opus-xhigh`, with 0.9999999999999994 of the traffic on the dearer arm". The other said "`opus-xhigh` alone". The quality was the same in both. Cause: the corners of the envelope are rounded to 12 decimals, as the routing code does, and I compared the unrounded budget with them. The last bit of a sum of costs then decided on which side of the last corner the budget fell. Fix: the budget is placed on the same 12-decimal grid, and the quality is still computed from the unrounded budget. No report prints this table, and parity check P07 passes before and after.
2. **P15 failed on its first run: a cost ratio of 2.45e-06 where the report has 0.16.** My `ratio` macro expanded without brackets, so a ratio of two ratios divided in the wrong order. The macro now puts its result in brackets. The parity check found a bug of mine here, which is what it is for.
3. **P03 and P04 failed on their first run on one value each**: 5.4e-20 in the report against an exact 0 in the warehouse. See the rule for an exact 0 above. My first version of that rule was too wide. It treated any two numbers under 1e-15 as equal and so hid real last-digit differences in the "largest difference" column. It now applies only when one side is exactly 0.
4. **The commit and push were refused.** See deviation 1.
5. **dbt cannot be installed in the environment of the analysis.** It would move `protobuf` and `python-dateutil`. It has its own locked environment. `duckdb` alone is in the main environment, as a dependency group, so that the Python checks can read the file.
6. **A wrapper of mine reported "exit 0" for a `make warehouse` that had failed** on one lint finding, a comment line of 122 characters. The wrapper printed the exit code of the last command of a group. I read each command's own exit code from then on and ran everything again. Gate 2C had the same kind of mistake, and I repeated it.
7. **Smaller ones, all fixed:** the first strict `dbt run` stopped on config paths that matched no model, some marts had no contract yet, and the linter had findings in two rounds. It has none now.

## Open questions for you

1. **The dbt v2 license.** The standard `dbt` package of the v2 line comes under a proprietary agreement. Accepting it is your decision. I asked earlier in the session and installed nothing. If you want Gate 3B on v2, say so. Nothing in the project stands in the way.
2. **Accounts and cost of Gate 3B.** Databricks and Snowflake both need an account, and both bill for the time a warehouse runs. That gate needs your yes in its own session.
3. **Two parts of the graders' table cannot be rebuilt from git.** P19 rebuilds how many stored answers of the bank were graded, how many were cut off, and how many get the bank's score when a cut-off answer scores 0. It does not rebuild the agreement of the grader as it is, because no committed file holds its grade of the cut-off answers. It does not rebuild the coding rows of Gate 2A's table, because they are on a sample of 388 tasks and no committed file names them. Two small exports from the store would close both. They would add files and change no result. Your call.
4. **What may go to a cloud warehouse.** All 17 sources are small tables in git, and I checked every landed column: none holds a prompt, an answer, or the text of a task. The longest cells are SHA-256 hashes. Two columns are worth your eye before Gate 3B. `parsed_answer` is the letter an arm chose. `rule` in `configs/live_flags.csv` says in a sentence why a task is flagged, for example that an option reads as a date.
5. **Is 1e-9 enough for "row for row"?** The alternative is to force one order of adding. I did not try DuckDB on a single thread, because Databricks and Snowflake will add in their own order whatever DuckDB does, and the tolerance is the rule that will also hold there.
## What Gate 3B must change for Databricks and Snowflake

The models should run as they are. What follows is everything I know that will not.

**Loading.**
- `land.py` writes into a DuckDB file. A cloud target needs its own loader: upload the committed files, then copy them into the schema `raw` with every column as text and the same four added columns (`_file`, `_file_sha256`, `_row`, `_loaded_at`). Keep the loader idempotent by file and row number.
- The row number must be the file's line order. A bulk copy does not promise an order, so the number has to come from the file and not from the copy.
- Only the files in git go up. See open question 4.

**Connection and names.**
- `warehouse/profiles.yml` needs a target for each engine. Credentials come from the environment and never go into the repo.
- The schemas `raw`, `seeds`, `staging`, `intermediate` and `marts` are used as they are named, through `macros/generate_schema_name.sql`. Databricks wants a catalog above them and Snowflake a database.
- Snowflake folds unquoted names to capitals. The models do not mind. `parity.py`, `incremental.py`, `questions.py` and `inventory.py` read results by lower-case column names and must fold them.
- The marts have columns named `mode`, `model`, `run`, `split`, `status`, `outcome` and `prompt`. No column is named `set`, `from` or `to`. Check the first list against each engine's reserved words before the first build.

**Types.**
- `macros/engine.sql` names `double`, `bigint` and `varchar` in one place each. Change them there.
- The contracts in `models/marts/*.yml` and the seeds in `seeds/seeds.yml` name types in YAML: `varchar`, `double`, `bigint`, `boolean`, `date`, `timestamp`. Check what each adapter accepts for these names and what it reports back, because a contract compares the two.
- `as_moment` casts a text like `2026-12-23 16:18:07` to `timestamp`, and `day_of` takes its date. Check that the session's time zone cannot move a day on either engine.
- A sum of whole numbers and a `count(*)` can come back in a wider type. The marts cast both to the count type already. A new model must do the same or its contract fails.

**Numbers.**
- Last digits of means will differ from DuckDB's and from the reports'. The parity tolerance of 1e-9 covers that. The largest difference on DuckDB is in the fourteenth digit.
- The four unit tests compare exact numbers. If an engine gives another last digit, round both sides in the test and say so.
- `round(x, 12)` places the corners of the envelope. Check that each engine rounds a double the same way at a tie, with the unit test of the envelope.
- The rule for an exact 0 in `parity.py` may need a look: another engine may give a tiny number where DuckDB gives 0.

**dbt.**
- `fct_answers` is incremental with a `unique_key`. Each adapter has its own default way to merge. Name the strategy for each target and run the two-step test of this gate on each.
- The adapters `dbt-databricks` and `dbt-snowflake` must be pinned beside dbt Core 1.12 in `warehouse/pyproject.toml`. If their pins clash, give each its own dependency group.
- `warehouse/.sqlfluff` lints in the DuckDB dialect. Either lint once per target or keep DuckDB as the dialect of record and say so.
- `make warehouse` and the pytest name the DuckDB file through `TOLLGATE_WAREHOUSE`. The cloud targets need their own Makefile targets, and they must not be part of `make test`, which sends nothing.

**What stays on the Mac.** The store of answers, every prompt, the text of every task, and RouterBench. The warehouse never read them.

## Run it yourself

```bash
make warehouse
```

```bash
make warehouse-sql
```

```bash
make warehouse-docs
```

The first lands the files, builds, tests, lints, and runs the parity checks, in under a minute. Run `make setup` once before it if dbt's environment is not installed yet. The second opens a read-only prompt for SQL. The walkthrough has five queries to type there. The third writes dbt's pages with the lineage graph into `warehouse/target/static_index.html`.
