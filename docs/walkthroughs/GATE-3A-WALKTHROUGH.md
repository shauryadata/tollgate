# Gate 3A walkthrough

This is for you, Shaurya. It explains what a warehouse is and how this one is built, in plain words, for someone who has not built one before. It has five queries for you to type yourself, and it ends with questions an interviewer is likely to ask, with short answers. Every count comes from `docs/warehouse/NUMBERS.md`, which is written from the results files in `results/warehouse/`.

## 1. What this gate made

Gates 2A, 2B and 2C left 17 small tables in git: every graded answer, every dollar spent, the task list. Until now only Python could read them. Each report had its own script that loaded a CSV file, filtered it, and computed a table.

Gate 3A puts those 17 files into one database and builds a set of clean tables on top, so that anyone can ask a question in SQL. The database is one file on your Mac, `warehouse/tollgate.duckdb`. It holds 87,008 landed rows, among them 46,662 graded answers.

One sentence had to be true at the end, with a test to prove it: every table of the reports that is a plain count, mean, or sum can be rebuilt from the warehouse in SQL, to the last digit. It is true. 23 checks compare 7,533 values with the results files of the earlier gates, and all are equal. The largest difference is in the fourteenth digit.

The gate sent no request, spent nothing, and made no account.

## 2. What a warehouse is

A warehouse is a database that is built for questions and not for an application.

An application's database is built for many small writes: one order, one login, one row at a time. A warehouse is built for few large reads: "what did each arm cost per right answer, by category". It holds history and nobody edits its rows by hand. It is filled by a pipeline that can be run again from the start.

Three ideas carry most of it:

- **Tables with a stated meaning.** For every table you can say in one sentence what one row is.
- **Layers.** Raw data comes in untouched. Cleaning happens in one place. The tables that people query come last.
- **Tests that run with every build.** A warehouse that nobody checks goes wrong without a sound: a join doubles some rows, and every number after it is a little too high.

## 3. Why the files are landed raw first

The loader (`src/tollgate/warehouse/land.py`) copies each file into one table of the schema `raw`, exactly as it is. Every column is text. An empty cell is an empty text. It adds four columns: the file's path, the file's hash, the row's number in the file, and the time of loading.

Why not clean while loading? Three reasons.

1. **You can always go back.** If a cleaning rule turns out wrong, the raw table still holds what the file said. You fix the rule and rebuild. Nothing has to be loaded again.
2. **A load cannot fail on one bad cell.** A number column with one empty cell would stop a typed load. As text everything goes in, and the cast is a visible line of SQL that a test can check.
3. **You can prove where a row came from.** The file, its hash, and the row number stay on the row all the way to the fact table. Any answer in the warehouse can be traced to a line of a committed file.

The loader is **idempotent**: running it twice changes nothing the second time. It knows a row by its file and row number. If a file's hash has changed, the file is taken out and loaded again whole. The loader can also stop after a named gate. Step 4 below uses that.

This pattern has a name: ELT, for extract, load, transform. Load first, transform inside the database.

## 4. "One row is"

The most useful question about any table is: what is one row? The answer is called the **grain** of the table.

- One row of `fct_answers` is one graded answer: one task, asked of one arm, in one run, as one sample.
- One row of `dim_tasks` is one task.
- One row of `mart_arm_summary` is one arm in one workload on one menu.

If you cannot say the grain, you cannot trust a count. Most wrong numbers in SQL come from joining two tables of different grain without noticing: join answers to chunks of spend, and every answer appears once per chunk.

So every model in this project states its grain in its description, has a **key** (the columns that make a row unique), and has a test that the key is unique and never empty. Where the key has several columns, the model also carries them joined into one text column, such as `answer_id`.

## 5. Facts and dimensions

Two kinds of table do most of the work.

A **fact** records things that happened. One row per event, with numbers you can add up. `fct_answers` is the main one: one answer, with its quality (1 or 0), its tokens, its list cost, and what was billed. Facts are long and narrow. The other facts here are `fct_bank_answers`, `fct_judge_verdicts`, `fct_public_test_runs`, and `fct_spend`.

A **dimension** describes the things that facts refer to. `dim_tasks` says which family and category a task is in. `dim_arms` says which model an arm is and what it costs per million tokens. `dim_runs` says which gate a run belongs to and whether its answers count. Dimensions are short and wide.

A fact points at its dimensions with keys: `task_id`, `arm`, `run`. A question is then almost always the same shape: take the fact, join the dimensions you need, filter, group, and add up. This shape is called a **star schema**, because a drawing of it has the fact in the middle and the dimensions around it.

Why not one big table with everything on every row? Because then a fact about an arm, such as its price, would be stored 46,662 times, and a correction would have to change every copy. In a dimension it is stored once.

On top of the facts and dimensions sit ten **report marts**, such as `mart_arm_summary` and `mart_spend_by_run`. Each is a table of a report, already grouped and added up. They exist so that a common question is one short query, and so that the rule of the analysis (which answers count, how a pooled workload is weighted) is written once and not in every query.

## 6. Three layers

The project has 44 models in three layers.

| Layer | Models | What happens there | Built as |
|---|---|---|---|
| Staging | 17 | One model per raw table. Renames columns, turns empty text into null, casts text to numbers, times and true or false. Nothing else | Views |
| Intermediate | 8 | The rules of the analysis: which answers count, cost from tokens and prices, the pooled weight of a task, the pairs of first and second answers | Views |
| Marts | 19 | The tables people query: 5 facts, 4 dimensions, 10 report marts | Tables, one of them incremental |

A **view** is a stored query. It holds no data and is computed when read. A **table** holds its rows. Staging and intermediate models are views because nobody queries them directly, and a view cannot be stale. Marts are tables because they are read often.

The rule that makes layers worth having: each layer reads only the layer below it. A mart never reads a raw table. So when a file changes its column names, one staging model changes and nothing else does.

## 7. dbt's words

dbt is a tool that turns a folder of SQL files into a warehouse. You write `select` statements. dbt works out the order to run them in, creates the tables and views, and runs the tests. It does not move data and it is not a database. The database here is DuckDB.

- **Source.** A table that dbt reads but did not make. Here: the 17 raw tables. They are declared in `models/staging/sources.yml`.
- **Seed.** A small CSV file that dbt loads itself. Here: 10 seeds with the arms, prices, runs, caps, and menus. They are written by a script from `configs/live.toml` and from constants of the analysis code, never by hand, and a test fails if a seed differs from what the script gives.
- **Model.** One `select` in one file. `{{ ref('stg_eval_scores') }}` in the SQL means "the model of that name". From these references dbt knows the order of the build and can draw the lineage graph.
- **Test.** A query that must return no rows. A **generic test** is a named one that you attach to a column in a YAML file: `unique`, `not_null`, `relationships` (every `task_id` of the fact exists in `dim_tasks`), `accepted_values` (a family is `mmlu_pro` or `livecodebench`). A **singular test** is a query of your own in `tests/`. This project has 258 data tests. 12 of them are singular tests that hold rules of the harness, such as "a batch is billed at half the list price" and "no gate billed more than its cap".
- **Contract.** A promise about a mart's shape: its column names and types are written in YAML, and the build fails if the SQL gives anything else. A test checks the data. A contract checks the shape. All 19 marts have one, and each of their 253 columns has a description.
- **Unit test.** A test of the logic on made-up rows. You give a model three rows of input and say which rows must come out. It runs without the real data. This project has 4: the upper envelope, the quality of the best mix at a budget, the Wilson interval, and the pooled weight.
- **Macro.** A piece of SQL with a name, written once and used in many models. The Wilson interval is a macro. So is every type name, because type names differ between engines.
- **Analysis.** A query that dbt compiles but does not build into a table. The parity checks and the questions are analyses.
- **Incremental model.** A table that a build adds to and does not rebuild. See the next section.

`dbt build` runs everything in order: seeds, models, tests. One build here runs 316 nodes and takes a few seconds.

## 8. The incremental build

Rebuilding a table from nothing is the simple way and it is always right. It gets slow when the table is large and only a little is new each day. An **incremental** model keeps what it has and takes only the new rows.

`fct_answers` is incremental. Its SQL says: on a later build, take only the rows that were loaded after the newest row I already hold. If a row comes again, it replaces the row with the same `answer_id`.

Incremental models are a common source of quiet errors, because the table's content now depends on the history of builds. So the gate asked for a proof. A test lands Gates 2A and 2B and builds: the fact holds 34,634 answers. It lands Gate 2C and builds again: the fact takes the new rows and holds 46,662. Then it builds everything from nothing into a second file and compares all 19 marts.

The result has two parts, and the second one is worth understanding.

- The 9 facts and dimensions are the same in every value.
- The 10 report marts are the same in every key, text and count. Some of their means differ in the last digits: 578 of 2,243,308 values in the run that wrote the numbers page, the largest by a relative 1.2e-13. The count moves a little from run to run.

The cause is not the incremental build. A mean is a sum, and a sum of floating-point numbers depends on the order in which the numbers are added: (a + b) + c can differ from a + (b + c) in the last bit. DuckDB adds on several threads, in an order that is not fixed. The control shows it: two builds from nothing, with the same rows, differ in the same way, in 574 values in that run. So the test demands exact equality where nothing is summed, and the tolerance of the parity checks, 1e-9, where a sum is involved.

This check also found one real fault, in a model of mine. See the report, "Problems hit", number 1.

## 9. DuckDB

DuckDB is a database that runs inside your own program and keeps everything in one file. There is no server to start and no account. It is built for analysis: it stores a table by column, so adding up one column of 46,662 rows does not read the others.

It is the right size for this gate: the whole warehouse builds in seconds on your Mac, costs nothing, and the same dbt project can later run on a cloud warehouse.

The file `warehouse/tollgate.duckdb` is not in git. It is built from the files that are.

## 10. How we know the SQL is right

The earlier gates computed every table in Python. The warehouse computes many of them again in SQL. Two pieces of code that should give the same number are a chance to check both.

The parity test builds the whole warehouse in a temporary file and runs 36 queries that read only the marts. Each query rebuilds one table of a report. Its rows are compared with the results file: a count, a text, and a true or false must be the same, and a number may differ by a relative 1e-9.

`docs/live/NUMBERS.md` has 105 sections. A registry names every one. 38 are rebuilt by a check. The other 67 are not a plain count, mean, or sum, and the registry says why for each: a result on held-out tasks, a bootstrap interval, a price from a linear program, a median, a projection. Those stay in Python. A test fails if the page gets a section that the registry does not name, so "every table" is checked and not claimed.

No mart disagreed with a report. The rule for the other case was fixed before the first check ran: tune neither, find the cause, report it.

One thing the warehouse does not do, on purpose: no mart reports a router's gain. A gain is only honest when the router is fitted on some tasks and scored on others, many times over. That needs the Python code. The one plan in the warehouse, `mart_plan_in_use`, is fitted and scored on the same tasks, so its two result columns carry `in_sample` in their names.

## 11. What will differ on Databricks and Snowflake

Gate 3B runs this same project on two cloud warehouses. The SQL was written to move, but some things will change. The report lists them in full. The main ones:

- **Loading.** DuckDB reads a local file. A cloud warehouse needs the files uploaded first. Only the small tables that are already in git may go there. Prompts, answers, and the text of tasks never leave your Mac.
- **Type names.** DuckDB says `varchar`, Databricks says `string`. Every type in the models is behind one macro file, so that is one place to change. The contracts and the seeds name types in YAML, and those need the same care.
- **Names in capitals.** Snowflake turns `task_id` into `TASK_ID` unless it is quoted. The models do not mind. The Python that compares results by column name does.
- **The last digits.** Another engine adds in another order, as section 8 showed. The parity tolerance covers it. The unit tests compare exact numbers today and may need a tolerance.
- **Accounts and cost.** Both need an account, and a cloud warehouse bills for the time it runs. That is your decision, in that gate.

## 12. Five queries to type yourself

Build the warehouse once, then open the prompt:

```bash
make warehouse
```

```bash
make warehouse-sql
```

Type each query and end it with a semicolon. The prompt opens the file read-only, so nothing you type can change it. To see every table: `select table_schema, table_name from information_schema.tables order by 1, 2;`

**1. A plain count.** How many answers does the warehouse hold?

```sql
select count(*) as answers
from marts.fct_answers
```

You should see:

| answers |
|---|
| 46,662 |

`marts` is the schema, `fct_answers` the table. This number is the row count of the three score files together.

**2. Group by.** How many answers did each gate collect, and how many were right?

```sql
select
    gate,
    count(*) as answers,
    sum(quality) as right_answers
from marts.fct_answers
group by gate
order by gate
```

You should see:

| gate | answers | right_answers |
|---|---|---|
| 2A | 1,948 | 1,793 |
| 2B | 32,686 | 28,440 |
| 2C | 12,028 | 11,245 |

`group by gate` makes one row out of all the answers of a gate. `count(*)` counts them, and `sum(quality)` adds up the 1s. These are all answers of a gate, also the ones that the reports do not count, such as answers to the first prompt.

**3. A join of a fact and a dimension.** How often is each model right on the main tasks, and what did its answers cost at list price?

```sql
select
    arms.model,
    count(*) as answers,
    round(100 * avg(cast(answers.quality as double)), 1) as right_percent,
    round(sum(answers.list_cost_usd), 2) as list_cost_usd
from marts.fct_answers as answers
inner join marts.dim_arms as arms
    on answers.arm = arms.arm
where answers.is_main
group by arms.model
order by list_cost_usd
```

You should see:

| model | answers | right_percent | list_cost_usd |
|---|---|---|---|
| claude-haiku-5-5 | 9,934 | 86.6 | 3.75 |
| claude-sonnet-5-6 | 9,934 | 89.9 | 23.83 |
| claude-opus-5-6 | 14,901 | 93.7 | 87 |

The fact knows the arm. Only `dim_arms` knows the arm's model. `on answers.arm = arms.arm` puts the two together. `is_main` keeps the first answer of each arm to each evaluation task. The cast turns the 1s and 0s into numbers with a fraction, so the mean is not cut to a whole number on any engine. Opus has three arms on the menu and the others two, so it has more answers.

**4. Two steps with a name.** How many main tasks did no arm get right?

```sql
with per_task as (
    select
        task_id,
        family,
        sum(quality) as arms_right
    from marts.fct_answers
    where is_main
    group by task_id, family
)

select
    family,
    count(*) as tasks_no_arm_got_right
from per_task
where arms_right = 0
group by family
order by family
```

You should see:

| family | tasks_no_arm_got_right |
|---|---|
| livecodebench | 34 |
| mmlu_pro | 162 |

`with per_task as (...)` names a first step, and the second step reads it like a table. This is a CTE, a common table expression. It lets you read a long query from top to bottom. The first step has one row per task. The second counts the tasks where no arm was right.

**5. A window function.** What did each gate spend by day, and what had it spent up to that day?

```sql
with per_day as (
    select
        gate,
        sent_on,
        sum(billed_usd) as billed_usd
    from marts.fct_spend
    group by gate, sent_on
)

select
    gate,
    sent_on,
    round(billed_usd, 2) as billed_usd,
    round(sum(billed_usd) over (partition by gate order by sent_on), 2) as billed_so_far_usd
from per_day
order by gate, sent_on
```

You should see:

| gate | sent_on | billed_usd | billed_so_far_usd |
|---|---|---|---|
| 2A | 2026-12-22 | 7.48 | 7.48 |
| 2B | 2026-12-23 | 24.95 | 24.95 |
| 2B | 2026-12-24 | 17.28 | 42.24 |
| 2C | 2026-12-24 | 12.23 | 12.23 |
| 2C | 2026-12-25 | 20.25 | 32.49 |

`sum(...) over (partition by gate order by sent_on)` is the window function. A `group by` folds rows into one. A window function keeps every row and gives it a number computed from its neighbours: here, the sum of the rows of the same gate up to that day. The last row of each gate is what the gate cost: $7.48, $42.24 and $32.49.

When these feel easy, read `docs/warehouse/QUESTIONS.md`. It has ten longer queries with their answers.

## 13. Questions you may be asked

**What is the grain of your fact table?** One graded answer: one task, one arm, one run, one sample. The key is those four columns, also carried as one text column. A test checks that it is unique.

**Why land the files as text first?** So that a load never fails on a bad cell, so that every cast is a line of SQL that a test can check, and so that a wrong cleaning rule can be fixed by a rebuild without loading again. Each row keeps its file, the file's hash, and its row number.

**What does dbt add over a folder of SQL scripts?** The order of the build from the references between models, tests that run with every build, contracts on the shape of a table, documentation with a lineage graph, and one project that runs on several engines.

**View or table?** A view is a stored query and is never stale, but it is computed on every read. A table is fast to read and must be rebuilt. Here the two lower layers are views and the marts are tables.

**What is an incremental model, and what can go wrong?** A table that takes only new rows on each build. It can drift from what a full build would give: a late row is missed, a changed row is kept in its old form, or a rule that depends on other rows goes stale. Here the filter is the load time, a row that comes again replaces the old one by its key, and a test builds both ways and compares every mart.

**Your two builds differed. Is that a bug?** In the last digits of some means, yes they differ, and no it is not a bug. A sum of floating-point numbers depends on the order of adding, and the engine adds on several threads. Two builds from nothing differ the same way. Counts, keys and texts are the same in every value.

**How do you know the marts are right?** 23 parity checks rebuild the plain tables of the reports from the marts and compare 7,533 values with the results files that the Python analysis wrote. All are equal to a relative 1e-9. A registry accounts for every one of the 105 sections of the numbers page.

**What is the difference between a test and a contract?** A test checks the data: this column is never empty. A contract checks the shape: this table has these columns of these types, and the build fails if not. A contract protects whoever reads the table from a silent change.

**What is a dbt unit test?** A test of a model's logic on made-up input rows, with the expected output rows. It does not touch the real data. It is the right tool for logic with edge cases, like the upper envelope: a point under a line, two points of the same cost.

**Why a star schema and not one wide table?** A fact about an arm is stored once in the dimension and not on every answer. Facts stay narrow, and a question is a join, a filter, and a sum.

**What is a window function? Give an example.** A function that computes over a set of rows related to the current row and keeps every row. The running spend of a gate by day is `sum(billed_usd) over (partition by gate order by sent_on)`. Others in this project: `rank()` to order the arms by the price of a right answer, `ntile(10)` to cut the tasks into ten groups by thinking length, `lead()` to find the next corner of the envelope.

**Why does the warehouse not compute the router's gain?** Because a gain is only honest on held-out tasks: fit on some, score on others, repeat over many splits, and resample for the interval. That is the Python analysis. A SQL table that fits and scores on the same tasks would look better than the truth. The one such table here says "in sample" in its column names.

**Why are the seeds written by a script?** So that the config has one home. If the price of a model changes in `configs/live.toml`, the seed follows, and a test fails until it does. A seed typed by hand would drift.

**What does idempotent mean for the loader?** Running it twice gives the same database as running it once. Here a second run adds 0 rows.

**What would you change for a table a thousand times larger?** Partition the fact by day, keep it incremental, build the report marts incrementally too where they are sums by day, and move to an engine that scales out. The layers, the tests, and the contracts stay as they are.

**What is the Wilson interval doing in SQL?** The reports give each share right with a 95% interval. To rebuild them, the interval is a macro: one formula, used by every mart. A unit test pins its values against the Python function.

## 14. Run it yourself

```bash
make warehouse
```

```bash
make warehouse-sql
```

```bash
make warehouse-docs
```

The first lands the 17 files, builds every model, runs every test, lints the SQL, and compares the marts with the reports. It takes under a minute and sends nothing. The second opens a prompt to type SQL at. The third writes dbt's own pages into one file, `warehouse/target/static_index.html`. Open it in a browser. The round button at the bottom right draws the lineage graph: every raw table on the left, every mart on the right, and the path between them.
