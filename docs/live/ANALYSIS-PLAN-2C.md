# Analysis plan for Gate 2C

Committed before the first evaluation request of a new arm, and before part B or part C read an evaluation row. The code that carries it out is committed with it: `src/tollgate/live/effort.py` (parts A and B), `escalation.py` (part C), `public_tests.py`, `tracking.py`, and the scripts under `experiments/live/`. A later change is listed in the gate report under "Deviations", with its reason.

After this commit no signal, predictor, or cut-off is added because of a result. What looks worth trying goes under the open questions of the report.

## What was known when this was written

This is said plainly because it decides how each number may be read.

- **All of Gate 2B's results for the five arms.** `docs/gates/GATE-2B-REPORT.md`, `results/live/routing.json`, `results/live/evaluation.json`. That includes the headline: the category router's gain over the best mix at 25% and at 50%.
- **Three rough numbers of the reviewer**, without intervals:
  1. The router is about 19% cheaper than the best mix at equal quality at the 25% budget, where the mix needs about 31%. At 50% it is about 25% cheaper, where the mix needs about 67%.
  2. In pilot run `p3`, under the old prompt, `opus-med` was right on all 30 and 30 tasks at about 80% and 75% of the cost of `opus-xhigh`. About 72% of Opus's cost on MMLU-Pro is output, and nearly all of that is thinking.
  3. The accuracy of `haiku-med` on MMLU-Pro falls from 95% to 67% from the first to the last tenth of its thinking length. `opus-xhigh` costs 2.8 times its mean on that last tenth, so the gain per dollar of escalating is flat. A learned version on 12 splits gained nothing over the category router, and a shuffled control did as well. The reviewer looked at MMLU-Pro tasks 1 to 3,000 and coding tasks 243 to 967.
- **From this gate, before this commit:** made-up data, and calibration tasks only. The public tests were run on the calibration answers of `haiku-med` and `haiku-high` (`results/live/public_tests.csv` at this commit holds those 176 rows and no other). No request of Gate 2C had been sent. No code of part B or C had read an evaluation row.

So part A is planned before its data exists. Part B on `claude5` is Gate 2B's result in other units, added after that result was known, and marked so wherever it appears. Part C is planned before its code reads an evaluation row, but it is **not a blind test**: its likely answer was known roughly. The report says so too.

## The three numbers

Each is fixed here. No other number can take its place, and a result of "no gain" is a result.

| Part | The number | Second |
|---|---|---|
| A | The best mix of `wide` minus the best mix of `claude5` at 25% of the cost of `opus-xhigh`. Pooled workload, mean of 60 splits, with the bootstrap interval. | The same at 50%. |
| B | The saving of the category router at equal quality at the 25% budget. Menu `claude5`, pooled, mean of 60 splits, with the bootstrap interval. | The same at 50%. |
| C | The gain of the primary escalation router over the category router at 25%. Menu `claude5`, pooled, mean of 60 splits, with the bootstrap interval. | The same at 50%. |

The budgets of this gate are 10%, 25%, 50%, 75%, and 100% of the mean cost of `opus-xhigh` asked directly on the scored tasks. A budget that some split cannot meet is "not feasible".

## Tasks, quality, cost, menus

- **Tasks.** The 4,000 MMLU-Pro and 967 LiveCodeBench evaluation tasks of `configs/live_manifest.csv`, sample 0. A second sample on the 500 and 200 tasks of run `c2`. The 128 and 88 calibration tasks before both.
- **Quality and cost.** As in Gate 2B: this repo's frozen graders, list cost from token counts. A cut-off or refused answer scores 0. A request that failed on every attempt is no answer.
- **Menus.** `claude5` is `haiku-med`, `haiku-high`, `sonnet-low`, `sonnet-med`, `opus-xhigh`, exactly as in Gate 2B. `wide` is `claude5` plus every new Opus arm (`opus-low`, `opus-med`) that finishes. The reference of both is `opus-xhigh`.
- **Which table.** Everything on `claude5` alone (part B, and part C on `claude5`) uses Gate 2B's table, row for row. Its category router, best mix, gain, and interval at 10%, 25%, 50%, and 100% must equal the ones Gate 2B stored, and the results files carry the largest difference. Part A's number and everything on `wide` use the tasks that all arms of `wide` answered, and score both menus on those same tasks, splits, and resamples. The tasks left out are counted.
- **Protocol.** 60 splits with seeds 0 to 59, 30% fitted, pooled weights 11,904 to 967. Routers by family and by category, the oracle, and the best mix, from Gate 2B's functions. No cold start in this gate.
- **Interval.** 1,000 resamples with seed 608. Each draws tasks with replacement inside each family, splits ten times with all copies of a task on one side, fits, solves, and scores. The 2.5th and 97.5th percentiles are moved so that the mean of the resamples is the estimate, and the unmoved ones are kept beside them. This is Gate 2B's code with this gate's budgets. The scatter over the 60 splits is called a spread.

## Part A. Does Opus need `xhigh` effort on these tasks?

Requests of the new arms are those of the main run, byte for byte, with only the arm changed. Every built prompt is checked against `configs/live_prompts.csv` before it is sent. No answer of pilot `p3` is reused: its MMLU-Pro requests had the bank's prompt, and its coding requests are bought again so that every answer of an arm comes from one run.

Reported:

1. **Seven arms** per family and pooled: quality with a Wilson interval, list cost, billed cost, input, output, and thinking tokens, how often it thinks, cut-offs, refusals, unreadable answers.
2. **Each new arm against `opus-xhigh`** on the same tasks: the difference in quality with a 95% task-bootstrap interval (1,000 resamples inside each family), the cost ratio, how many tasks got better and worse. The margin is **one point**, fixed here. The report states for the pooled workload whether the interval excludes 0 and whether it lies above -1.0.
3. **Every effort step of every model** (`haiku-med` to `haiku-high`, `sonnet-low` to `sonnet-med`, `opus-low` to `opus-med`, `opus-med` to `opus-xhigh`): the added cost for one more right answer if every task takes the step, beside the shadow price of each budget on each menu. A step that buys no right answer has no such cost.
4. **The number**, and the same at every other budget and in each family alone.
5. **Routers on `wide`**: category and family router against the best mix of `wide`, with gains, intervals, where the category router sends each category at 25% and 50%, planned against delivered quality, and shadow prices. Next to it, each router on `wide` minus the same router on `claude5`.
6. **The oracle on `wide`**, built on first answers, scored on first and on second answers.
7. **The frontier figure** with both menus.

About the number: the best mix is chosen with hindsight on the scored side, as in Gate 2B. A larger menu can never lower it. So the number is zero or more **by construction**, and its interval says how sure its size is, not whether its sign could be the other one. The router differences of item 5 have no such floor and are reported beside it.

## Part B. What is the router worth in money?

No request. Gate 2B measured the gain in points at equal cost. Part B reads the same two frontiers the other way.

- In one split, take the quality that the router delivers at a budget, exactly as the headline measures it: the router's frontier on the held-out tasks, read at the budget.
- Find the lowest mean cost at which the best mix of single arms reaches that quality on the same held-out tasks.
- **Saving = 1 - what the router pays / what the mix pays.** The router pays the budget. Where its frontier has ended below the budget, it pays its own lowest cost for that quality, so that a router equal to the mix saves exactly nothing at every budget.
- The saving is the mean over the splits in which the mix reaches that quality. If the mix cannot reach it at any cost, that is recorded with the number of splits, and such a split enters neither the mean nor a resample's mean.
- The interval comes from the same bootstrap as the gain.

Reported: the number, the same at 50%, at 10% and 75% (and 100%), for the family router, and for both routers on `wide` once part A is in. Also what the mix needs as a share of the cost of `opus-xhigh`.

On `claude5` this was added after Gate 2B's results were known. It is the same result in other units, and every place that shows it says so.

## Part C. Can the cheap call say when to escalate?

No request. One free step runs first: the public tests of the coding tasks on the probe's code (below).

### The policy

Every task goes to the probe `haiku-med` first, and the probe is always paid. The policy then keeps the probe's answer or pays one stronger arm of the menu as well, and takes that arm's answer.

- **Options.** Keep, or escalate to any other arm of the menu. Keeping costs the probe. Escalating costs the probe plus the arm.
- **Choice.** Gate 1's dual rule on per-task predictions: the option with the largest predicted quality minus price times predicted added cost. The added cost of keeping is 0.
- **Budgets.** Shares of the cost of `opus-xhigh` asked directly, as for every other policy. The best mix is the mix of arms asked directly.
- **Scoring.** The same function that scores the category router: the price is swept over Gate 1's grid, every plan is scored on the held-out tasks with what it truly pays, and the upper envelope is read at the budget. The gain is this minus the category router of the same split. The category router is Gate 2B's: asked directly, no probe.
- **The price set on the fitted side.** The gate's prompt also says that the price is set on the fitted side to meet the budget. Read as a rule that could run, that is a different score: one price, chosen on the fitted tasks, used on tasks it has not seen, which may then spend more or less than the budget. Both cannot be the number. The number is the envelope score, because it is the one that is comparable with the category router. The fixed-price version is reported beside it for the escalation router, the category router, and the category router with the probe paid: what each delivers and what each spends. This reading is mine, and the report names it as a point for the reviewer.
- **A caution on the envelope.** The envelope picks the best plans with hindsight on the scored side. A policy with per-task predictions has more distinct plans than the category router, so it gets more of that hindsight. The shuffled control has as many plans and no information, and shows how much that is.

### Signals

Everything comes from the probe's own response or from the task. Never a grade.

| Signal | What it is |
|---|---|
| thinking tokens, output tokens, input tokens | as log(1 + count) |
| thought | thinking tokens above 0 |
| cut off | the answer ended at the token limit |
| parsed | a letter, or a code block, could be read |
| public tests: all passed, share passed, timed out | coding only, 0 elsewhere |
| family, category | the task's own |

**Public tests.** A coding task shows a few example tests in its prompt. They are run on the probe's code in the locked grading container, with the frozen grader, the same 6 seconds, one container at a time. The hidden tests are never decoded for this and never a signal. The grader stops at the first test that fails, so "share passed" is the share of the public tests that passed before the first failure. An answer that was cut off, refused, or has no code is not run and gets zeros. The outcomes are committed as `results/live/public_tests.csv`.

### Predictors

Everything is fitted on the fitted side only: the models, the scaling, the category columns, the cut points.

- **Primary: `logistic`.** In each family, one logistic regression per option for "this option's answer is right" (L2 with C = 1, signals scaled, one column per category), and one ridge regression per option for the log of its cost (alpha = 1, brought back to dollars with the mean of exp(error) on the fitted tasks). One model per family because a signal such as thinking length means something else in each.
- **Secondary**, with the spread over the 60 splits and no interval. The report does not name the best of them as the result.
  - `boosted`: gradient boosting on the same inputs (100 trees of at most 8 leaves, learning rate 0.05, at least 20 tasks per leaf).
  - `levels`: a table of means by category and three levels of the probe's thinking length, each cell pulled toward its category's mean with the weight of 10 tasks. The cut points are the thirds of the fitted tasks.
  - `two_probes`: the primary with `haiku-high` as a second probe. Its signals are added, and whether the two answers agree (the same letter, or the same number of public tests passed). Both probes are paid on every task, and either answer may be kept.

### Controls

- `shuffled`: every task gets the signals of another task of its family, then the primary is fitted and scored as usual.
- `random`: the primary's plans with the tasks picked at random. In each family every option gets the same share of the tasks, in expectation.
- `category_probe`: the category router with the probe paid on every task.
- The ceiling: an oracle that knows every arm's first answer, scored on second answers, asked directly and with the probe paid. On the tasks that were answered twice.

### What else is reported

1. **The number** and the same at every budget, over the best mix as well, in each family alone, and on `wide` once part A is in.
2. **Prediction quality** on the held-out sides: AUC and Brier score of "this answer is right" for each option and family, the reliability table of "the probe is right" in ten bins, and the error and bias of the predicted cost. For the primary, and for category means alone.
3. **Why.** Per family, the tasks in tenths of the probe's thinking length (ties in the manifest's order): the accuracy of each arm, its cost against its own mean, and the points gained per dollar of escalating to it. One figure.
4. **A guarantee.** In each split and family, half of the fitted tasks fit the model for "the probe is right". On the other half the kept set is chosen by a threshold on the prediction. Ten sizes are tried, a tenth to all of that half. A size passes if the exact binomial bound (Clopper and Pearson) on the share of wrong answers among the kept ones is at most 5%. Each size is tested at 99.5%, so that the choice among ten is covered at 95%. The largest size that passes is taken, and nothing is kept if none passes. Reported on the held-out sides: the share kept, the share wrong among the kept, and in how many splits it stayed at or below 5%.
5. **More and less data.** The number with 10%, 50%, and 70% of the tasks fitted, as a spread.
6. **The second sample.** The policy fitted on first answers, scored on the held-out tasks that have a second answer: it reads the signals of the probe's second answer and is graded on every arm's second answer. Next to the category router on the same answers. A spread.
7. **Asking twice.** On the tasks with two answers of `haiku-med`: when the two differ (another letter, or another number of public tests passed), how often each is right and how often each stronger arm is right. A table. No policy.
8. **MLflow.** One run per menu, predictor, and share of fitted tasks, with its parameters, its metrics, the results file, and the figure, in a local file store. `mlruns/` is not in git. `results/live/escalation_runs.csv` is the committed export. MLflow holds no number that is not in a results file. MLflow 3.18.2 keeps its file store in maintenance mode and uses it only when `MLFLOW_ALLOW_FILE_STORE=true` is set, which the code does.

The interval of the number resamples the whole of the primary's pipeline, task by task. Its draws are those of Gate 2B's interval, so the category router and the best mix in each resample are the same ones (a unit test checks this).

## Checks on made-up data

`experiments/live/escalation_check.py`, run before this commit. Everything in `results/live/escalation_check.json` is made up and says nothing about any model. Two worlds have the real tasks' families and categories and five options priced like Gate 2B's arms. In `nothing` the probe's signals are noise. In `something` they show how hard a task is.

| Check | What should come out | What came out (`results/live/escalation_check.json`) |
|---|---|---|
| `nothing`: the escalation router against the category router | Below zero, because the probe costs money and tells nothing. No claimed gain. | -0.31 points at 25% and -0.24 at 50% (`worlds`, `mean_gain_over_category`). The interval lay above zero in 0 of 20 datasets (`claims_a_gain`). Against the category router with the probe paid: -0.03 and +0.02 points (`escalation_minus_category_with_probe_paid`, six splits of three datasets). |
| `nothing`: the shuffled control | The category router with the probe paid, plus whatever the envelope's hindsight adds. | 86.80% against 86.75% at 25%, 89.70% against 89.67% at 50% (`quality_on_six_splits`). The hindsight is worth about 0.05 points here. |
| `something`: the escalation router against the category router | A gain, and an interval that finds it. | +0.46 points at 25% and +1.01 at 50%. The interval lay above zero in 85% and in 100% of 20 datasets, and covered the mean gain in 100% and 95% (`covers_the_truth`). |
| The width of the interval | Not narrower than the estimate's own scatter. | The resamples scatter more than the estimate does over datasets: 0.14 and 0.12 points against 0.08 and 0.06 in `nothing`, 0.19 and 0.21 against 0.13 and 0.17 in `something` (`sd_of_the_resamples`, `sd_of_the_estimate`). So the interval is wider than it has to be. It errs toward claiming nothing. |
| `known`: two arms, and a signal that says exactly when the probe is wrong | The gain over the best mix that can be worked out: 10.08 points at 25%, 17.39 at 50%. | 10.02 and 17.44 (`known/gain`). |
| Escalating at random | On the line between "probe alone" and "probe plus the strong arm". | The largest distance from the line is 1e-16 (`known`). |
| A router whose plans are the single arms | Gain 0 and saving 0 at every budget. | Gain 0, saving at most 3e-15 (`saving/router_equals_mix`). One added plan that delivers at a quarter of the cost what the mix delivers at half: saving 0.50. |

The interval check was run with 20 datasets per world and 40 resamples of each, so "85%" is 17 of 20. It is a check of the code's direction and rough calibration, not a measurement of coverage.

The other unit tests of this gate are in `tests/test_live_effort.py`, `test_live_escalation.py`, `test_live_public_tests.py`, `test_live_tracking.py`, and `test_live_gate2c_reports.py`. The last one runs all three reports from the loader to the results file on a made-up world.

## If the plan meets a surprise

- **Refusals.** The rule is the one in the code: a first chunk of at most 50 per arm and family, and 2% per chunk and per block. An arm that the rule stops in either family is taken out of the run so that the other arm can finish, and it leaves `wide`. Its answers stay as a record. Nothing is reworded and nothing is retried.
- **An arm that does not finish** has fewer rows than the main run has tasks. It leaves `wide`. If neither finishes, `wide` is `claude5`, and part A reports that its number could not be measured.
- **Money.** After the calibration, and once more after block 1 of the main run, the rest of the gate is projected from the measured means, as Gate 2B's stop rule did. If what is spent plus that projection is above the $50 cap, both arms do not fit. Then nothing more is sent and Shaurya is asked. No task and no arm is dropped here on my own. The total with the harness's safety factor of 1.5 is printed beside it. The ledger refuses any chunk that would cross the cap, whatever a projection says.
- **Time limit.** Every coding answer that the 6 seconds stopped is graded once more by the same grader, one container at a time, as in Gate 2B. The last result counts and the first stays on record.
- **The mix cannot reach the router's quality** in some split: see part B.
- **A budget that is not feasible** for the escalation router (the probe alone can cost more than a small budget in one family) is reported as not feasible, not as zero.

## Not in this gate

No change to either grader, to the prompts, to the flags, to `claude5`, or to any number of Gate 2B. No MMLU-Pro task beyond the 4,000. No `opus-high`, no Opus with thinking off, no other provider. No request for part B or C. Nothing is made public.

## Changes after the commit

Each is also listed in the gate report under "Deviations".

- **24 Dec, the public tests.** One evaluation coding task, `abc350_c`, shows no public test. There is nothing to run for it. Its answers are not run and get the zeros of an answer that was not run, and its row says 0 public tests. The first run of the public tests on evaluation answers stopped at this task with an error. The rule was written then, before any outcome of that run was read and before part C read a row.
- **24 Dec, a refused answer.** The API reports no count of thinking tokens for an answer it refused. The signals "thinking tokens" and "thought" are 0 for it. One evaluation answer of each probe is refused. The first run of part C stopped on the missing value before it scored anything, and the rule was written then.
