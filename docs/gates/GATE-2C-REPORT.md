# Gate 2C report: effort, the saving at equal quality, and escalation

Three questions, one number each, fixed in `docs/live/ANALYSIS-PLAN-2C.md` before its data was read. Budgets are shares of the mean cost of `opus-xhigh`. Brackets hold 95% intervals.

<!-- numbers start -->
| Number | Value |
|---|---|
| **A. Best mix of `wide` minus best mix of `claude5` at 25%, points, 95% interval** | 0.00 [-0.03, 0.15] |
| A. The same at 50% | +0.65 [0.43, 0.92] |
| **B. Saving of the category router at equal quality at 25%, `claude5`, 95% interval** | 19.4% [6.0%, 32.9%] |
| B. What the best mix pays for that quality, as a share of `opus-xhigh` | 31.2% |
| B. The same saving at 50% | 26.2% [15.5%, 34.2%] |
| B. What the best mix pays at 50% | 67.8% |
| **C. Escalation router minus category router at 25%, `claude5`, points, 95% interval** | +0.37 [0.05, 0.73] |
| C. The same at 50% | +0.10 [-0.21, 0.41] |
<!-- numbers end -->

**A. Does Opus need `xhigh` effort on these tasks? At a quarter of Opus's cost it makes no difference: with Opus at `low` and `medium` effort on the menu, the best mix of single arms is 0.00 points [-0.03, 0.15] better than without them. At 50% it is 0.65 points [0.43, 0.92] better.** Both new arms answered the same 4,967 tasks. They cost 68% and 71% of `opus-xhigh` and get 0.83 and 0.58 points fewer right, and both gaps are measured. So `xhigh` does buy something over `medium`: 0.58 points [0.18, 1.00] for 41% more money. That is worth its price only when the budget is close to Opus's own cost. This number cannot be negative by construction. The category router, which could lose, gains 0.90 points [0.58, 1.25] from the new arms at 25%.

**B. What is the router worth in money? 19.4% [6.0, 32.9] of the cost at equal quality.** At the quality that the category router reaches for 25% of Opus's cost, the best mix of single arms has to pay 31.2%. At the 50% budget the saving is 26.2% [15.5, 34.2]. This is Gate 2B's gain of 0.7 points read the other way, from the same frontiers. **It was added after that gain was known,** so it is a translation and no new evidence.

**C. Can the cheap call say when to escalate? A little: +0.37 points [0.05, 0.73] over the category router at 25%, and +0.10 [-0.21, 0.41] at 50%.** The router asks `haiku-med` first and decides from that answer's own signals. At 25% the interval lies just above zero. At 50% and above, the data shows no gain. In coding alone the gain is 1.6 points [0.6, 2.6] at 25%, because the example tests of a task can be run on the cheap answer. **This was not a blind test:** Gate 2B's results and three rough numbers of the reviewer were known when the plan was written.

## What this means for someone who pays an API bill

- **Opus at `xhigh` on every task is rarely the best use of the money.** `opus-med` costs 29% less and gets 0.6 fewer answers right in 100 [0.2, 1.0]. `opus-low` costs 32% less and gets 0.8 fewer [0.4, 1.2]. Through the step from `medium` to `xhigh`, one more right answer costs $0.28 at list prices. The best mix of the seven arms buys one for $0.04 at a quarter of Opus's cost and for $0.14 at half.
- **Without a router, a cheaper Opus pays from half of Opus's cost on.** The new arms change nothing for the best mix at 25%, add 0.65 points at 50%, and add 1.15 points [0.82, 1.51] at 75%.
- **With a router, it pays already at a quarter.** With seven arms the category router gets 90.2% right at 25% of the cost of `opus-xhigh`, which gets 93.9%. That is 1.6 points [1.0, 2.1] over the best mix, and the best mix would need 39% of Opus's cost for it: a saving of 36% [25, 45].
- **A router is worth about a fifth of the bill at the same quality, with a wide margin.** Against the best that random splitting between models can do, the category router of Gate 2B needs 19% less money for the same share of right answers at the 25% budget, and 26% less at 50%. The intervals run from 6% to 33% and from 16% to 34%. In coding alone the data shows no saving.
- **Asking the cheap model first pays where its answer can be checked.** On coding tasks, running the task's own example tests on Haiku's code and escalating the failures gains 1.6 points over the category router at a quarter of Opus's cost. On multiple choice the gain is 0.4 points at 25% and nothing measurable above.
- **The length of the cheap model's thinking is a real sign of a hard task, but a weak guide for spending.** Haiku's accuracy falls from 94% to 65% from its shortest to its longest thinking on MMLU-Pro. Opus costs 6 times as much on the longest tenth as on the shortest, so a dollar of escalation buys only about twice as much there.
- **A promised error rate needs more graded tasks than this.** "At most 5% wrong among the kept cheap answers, with 95% confidence" could be certified in 3 of 60 splits on coding and 1 of 60 on multiple choice.
- **The headroom is small.** A perfect per-task router, scored on answers it has not seen, holds about 3 points over the best mix at 25% and under 1 point at 50%.

Every number below names its results file (in `results/`, add `.json`) and the key inside it. The tables are written by `experiments/live/live_numbers.py` from those files, and a test fails if they fall out of date. The full list is the last part of `docs/live/NUMBERS.md`. Gains are in points: 1 point is 1 more right answer in 100. A saving is a share of cost. Parentheses hold the 5th to 95th percentile of the 60 splits, which is a spread and no interval.

## What was built

| Step | What exists now | Main files |
|---|---|---|
| 0. Setup | Gate 2B is under the finished caps, so nothing more can be sent for it. The 2,735 empty thinking blocks are gone from the 108 raw files that were saved before Dec 23, 18:00 UTC, and every other field of every record is equal (`live/thinking_removed`). MLflow 3.18.2 is pinned in a dependency group of its own. | `results/live/thinking_removed.json`, `pyproject.toml`, `.gitignore` |
| 1. Plan and code | The plan, committed before the first evaluation request of a new arm and before part B or C read an evaluation row (`df95481`). The code of all three parts, and checks of it on made-up data. | `docs/live/ANALYSIS-PLAN-2C.md`, `src/tollgate/live/effort.py`, `escalation.py`, `public_tests.py`, `tracking.py`, `experiments/live/escalation_check.py` |
| 2. Config and dry runs | The arm `opus-low`, the menu `wide`, Gate 2C with its cap of $50, and its runs. A dry run of each before anything was sent. Every request of a new arm equals the one of the main run in every field but the arm, and every built prompt is checked against its stored fingerprint before it is sent. | `configs/live.toml`, `configs/live_prompts.csv` |
| 3. Checks and calibration | The free checks of models and prices. Six single requests with their accounting. The calibration run: both arms on 128 MMLU-Pro tasks twice and 88 coding tasks once, 688 answers, none refused or cut off. | runs `dsmoke`, `d0`, `results/live/api_check_2c.json`, `effort_calibration.json` |
| 4. Main run and second sample | `d1`: 9,934 answers from both new arms on all 4,967 tasks, in four blocks. `d2`: 1,400 second answers on the 500 and 200 tasks of `c2`. 4 of these 11,334 answers were refused, and none is missing. | runs `d1`, `d2`, `results/live/eval_scores.csv`, `effort_spend.csv`, `effort_after_block_1.json` |
| 5. Parts B and C on five arms | The example tests of every coding task on the code of both probes, in the locked grading container. The saving at equal quality and the escalation router on Gate 2B's menu. | `results/live/public_tests.csv`, `saving.json`, `escalation.json`, `escalation_runs.csv` |
| 6. Everything on seven arms | Part A in full, and parts B and C again on `wide`. | `results/live/effort.json`, `escalation_wide.json` |
| 7. Pages | Five figures, the numbers page, this report, and the walkthrough. | `figures/live/`, `docs/live/NUMBERS.md`, `docs/walkthroughs/GATE-2C-WALKTHROUGH.md` |

## Spend

`live/effort` `spend`, from the ledger. The gate spent **$32.49** of its cap of $50, for 12,028 requests in 117 batches and single requests. The prompt expected about $32. Every request was answered at its first attempt. Every batch answer was billed at half the list price, and the answers' billed costs add up to the ledger to the cent. A test checks both. Parts B and C sent nothing.

<!-- spend start -->
| Run | Requests | Projected before the run | Billed |
|---|---|---|---|
| dsmoke | 6 | $0.1494 | $0.0390 |
| d0 | 688 | $2.4708 | $2.1580 |
| d1 | 9,934 | $36.1785 | $25.9414 |
| d2 | 1,400 | $5.9972 | $4.3475 |
| total | 12,028 | $44.7960 | $32.4858 |
<!-- spend end -->

## Part A. Does Opus need `xhigh` effort on these tasks?

Two more arms answered the same tasks: `opus-low` and `opus-med`, which are `claude-opus-5-6` with adaptive thinking at effort `low` and `medium`. The requests are those of Gate 2B's main run, byte for byte, with only the effort changed. `live/effort`.

### Seven arms on the same tasks

<!-- arms pooled start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-low | opus-med | opus-xhigh |
|---|---|---|---|---|---|---|---|
| Quality, 95% interval | 86.0% [84.9%, 87.0%] | 86.1% [85.0%, 87.0%] | 89.2% [88.2%, 90.0%] | 89.6% [88.6%, 90.4%] | 93.1% [92.3%, 93.8%] | 93.3% [92.6%, 94.0%] | 93.9% [93.2%, 94.6%] |
| List cost per task, mean | $0.000230 | $0.000284 | $0.00166 | $0.00185 | $0.00377 | $0.00393 | $0.00553 |
| Cost, share of `opus-xhigh` | 4.2% | 5.1% | 30.0% | 33.4% | 68.1% | 71.1% | 100.0% |
| Billed cost per task, mean | $0.000115 | $0.000142 | $0.000829 | $0.000924 | $0.00188 | $0.00197 | $0.00277 |
| Input tokens, mean | 349 | 349 | 349 | 349 | 349 | 349 | 349 |
| Output tokens, mean | 390 | 499 | 96 | 115 | 119 | 127 | 207 |
| Thinking tokens, mean | 333 | 450 | 42 | 71 | 59 | 69 | 159 |
| Answers with any thinking | 70.5% | 87.5% | 30.5% | 58.8% | 28.5% | 32.8% | 60.0% |
| Cut off by `max_tokens` | 0.17% | 0.34% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Refused | 0.04% | 0.02% | 0.05% | 0.05% | 0.05% | 0.05% | 0.05% |
| No answer could be read | 0.00% | 0.00% | 0.12% | 0.12% | 0.02% | 0.02% | 0.00% |
<!-- arms pooled end -->

`arms`. All seven arms answered all 4,967 tasks, so no task is left out (`tasks`).

- **The two new arms sit close together, a little below `opus-xhigh` and far above Sonnet.** Pooled, `opus-low` gets 93.1% right, `opus-med` 93.3%, `opus-xhigh` 93.9%, and `sonnet-med` 89.6%.
- **They cost 68% and 71% of `opus-xhigh`.** On MMLU-Pro it is 64% and 67%. On coding it is 82% and 84%, because most of a coding answer is the code itself, which costs the same at every effort.
- **Lower effort mostly means thinking less often.** On MMLU-Pro `opus-low` thinks on 31% of the tasks, `opus-med` on 35%, and `opus-xhigh` on 63%. On coding it is 3.5%, 3.8%, and 23%.
- **No answer of a new arm was cut off.** Two of 4,000 MMLU-Pro answers per arm were refused, and for one more per arm no letter could be read.

<!-- arms mmlu start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-low | opus-med | opus-xhigh |
|---|---|---|---|---|---|---|---|
| Quality, 95% interval | 85.7% [84.5%, 86.7%] | 85.6% [84.5%, 86.7%] | 88.8% [87.8%, 89.7%] | 89.2% [88.2%, 90.1%] | 92.9% [92.1%, 93.7%] | 93.2% [92.4%, 93.9%] | 93.8% [93.0%, 94.5%] |
| List cost per task, mean | $0.000162 | $0.000200 | $0.00126 | $0.00143 | $0.00291 | $0.00307 | $0.00457 |
| Cost, share of `opus-xhigh` | 3.6% | 4.4% | 27.6% | 31.4% | 63.7% | 67.2% | 100.0% |
| Billed cost per task, mean | $0.0000811 | $0.000100 | $0.000631 | $0.000717 | $0.00146 | $0.00153 | $0.00228 |
| Input tokens, mean | 323 | 323 | 323 | 323 | 323 | 323 | 323 |
| Output tokens, mean | 260 | 336 | 62 | 79 | 81 | 89 | 164 |
| Thinking tokens, mean | 246 | 326 | 40 | 68 | 62 | 72 | 155 |
| Answers with any thinking | 72.4% | 88.2% | 32.5% | 62.5% | 30.6% | 35.1% | 63.0% |
| Cut off by `max_tokens` | 0.00% | 0.05% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Refused | 0.03% | 0.03% | 0.05% | 0.05% | 0.05% | 0.05% | 0.05% |
| No answer could be read | 0.00% | 0.00% | 0.12% | 0.12% | 0.03% | 0.03% | 0.00% |
<!-- arms mmlu end -->

<!-- arms code start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-low | opus-med | opus-xhigh |
|---|---|---|---|---|---|---|---|
| Quality, 95% interval | 90.0% [87.9%, 91.7%] | 91.3% [89.4%, 92.9%] | 93.8% [92.1%, 95.1%] | 93.7% [92.0%, 95.1%] | 95.0% [93.5%, 96.2%] | 95.0% [93.5%, 96.2%] | 95.7% [94.2%, 96.8%] |
| List cost per task, mean | $0.00106 | $0.00132 | $0.00654 | $0.00695 | $0.0143 | $0.0146 | $0.0174 |
| Cost, share of `opus-xhigh` | 6.1% | 7.6% | 37.5% | 39.9% | 82.3% | 83.6% | 100.0% |
| Billed cost per task, mean | $0.000531 | $0.000661 | $0.00327 | $0.00347 | $0.00717 | $0.00728 | $0.00871 |
| Input tokens, mean | 663 | 663 | 663 | 663 | 663 | 663 | 663 |
| Output tokens, mean | 1,990 | 2,513 | 521 | 562 | 585 | 596 | 739 |
| Thinking tokens, mean | 1,401 | 1,985 | 75 | 110 | 24 | 35 | 205 |
| Answers with any thinking | 47.1% | 78.7% | 6.0% | 13.3% | 3.5% | 3.8% | 23.2% |
| Cut off by `max_tokens` | 2.28% | 3.93% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Refused | 0.21% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| No answer could be read | 0.00% | 0.00% | 0.10% | 0.00% | 0.00% | 0.00% | 0.00% |
<!-- arms code end -->

### Each new arm against `opus-xhigh`

The plan fixed a margin of one point: does the interval of the difference exclude zero, and does it lie above -1.0?

<!-- against reference start -->
| Arm | Workload | Tasks | Quality minus `opus-xhigh`'s, points | Tasks better and worse | Cost, share of `opus-xhigh` | Interval excludes 0 | Interval lies above -1.0 |
|---|---|---|---|---|---|---|---|
| `opus-low` | Pooled | 4,967 | -0.8 [-1.2, -0.4] | 22 and 62 | 68.1% | yes | no |
| `opus-low` | MMLU-Pro | 4,000 | -0.9 [-1.3, -0.4] | 21 and 55 | 63.7% | yes | no |
| `opus-low` | LiveCodeBench | 967 | -0.6 [-1.2, -0.1] | 1 and 7 | 82.3% | yes | no |
| `opus-med` | Pooled | 4,967 | -0.6 [-1.0, -0.2] | 26 and 55 | 71.1% | yes | no |
| `opus-med` | MMLU-Pro | 4,000 | -0.6 [-1.0, -0.2] | 25 and 48 | 67.2% | yes | no |
| `opus-med` | LiveCodeBench | 967 | -0.6 [-1.2, -0.1] | 1 and 7 | 83.6% | yes | no |
<!-- against reference end -->

`against_reference`. A bootstrap over tasks, on the tasks that both arms answered.

- **Both new arms are worse than `opus-xhigh`, by less than a point.** Pooled, `opus-low` is 0.83 points lower [-1.22, -0.41] and `opus-med` is 0.58 points lower [-1.00, -0.18]. Both intervals exclude zero.
- **Neither interval lies above the margin.** Their lower ends are -1.22 and -1.004. So the data does not show that a new arm is within one point of `opus-xhigh`. For `opus-med` it misses by a hair.
- **In coding both new arms differ from `opus-xhigh` on 8 of 967 tasks**: right on 1 where it is wrong, and wrong on 7 where it is right.

### Every effort step, beside what the router pays at the margin

<!-- steps start -->
| Step | Workload | Quality, points | Tasks better and worse | Cost ratio | Added cost per task | Cost of one more right answer |
|---|---|---|---|---|---|---|
| `haiku-med` to `haiku-high` | Pooled | +0.1 [-0.5, 0.7] | 120 and 108 | 1.24 | $0.0000547 | $0.0703 |
| `haiku-med` to `haiku-high` | MMLU-Pro | 0.0 [-0.6, 0.6] | 87 and 88 | 1.23 | $0.0000380 | it buys no right answer |
| `haiku-med` to `haiku-high` | LiveCodeBench | +1.3 [-0.1, 2.8] | 33 and 20 | 1.25 | $0.000261 | $0.0194 |
| `sonnet-low` to `sonnet-med` | Pooled | +0.4 [-0.1, 0.9] | 82 and 65 | 1.11 | $0.000190 | $0.0466 |
| `sonnet-low` to `sonnet-med` | MMLU-Pro | +0.4 [-0.1, 1.1] | 76 and 58 | 1.14 | $0.000173 | $0.0384 |
| `sonnet-low` to `sonnet-med` | LiveCodeBench | -0.1 [-0.8, 0.6] | 6 and 7 | 1.06 | $0.000407 | it buys no right answer |
| `opus-low` to `opus-med` | Pooled | +0.3 [-0.1, 0.6] | 42 and 31 | 1.04 | $0.000164 | $0.0646 |
| `opus-low` to `opus-med` | MMLU-Pro | +0.3 [-0.1, 0.7] | 38 and 27 | 1.05 | $0.000159 | $0.0580 |
| `opus-low` to `opus-med` | LiveCodeBench | 0.0 [-0.5, 0.6] | 4 and 4 | 1.02 | $0.000223 | it buys no right answer |
| `opus-med` to `opus-xhigh` | Pooled | +0.6 [0.2, 1.0] | 55 and 26 | 1.41 | $0.00160 | $0.276 |
| `opus-med` to `opus-xhigh` | MMLU-Pro | +0.6 [0.2, 1.0] | 48 and 25 | 1.49 | $0.00150 | $0.260 |
| `opus-med` to `opus-xhigh` | LiveCodeBench | +0.6 [0.1, 1.2] | 7 and 1 | 1.20 | $0.00286 | $0.460 |
<!-- steps end -->

<!-- shadow wide start -->
| Workload | Budget | Budget per task | Points per dollar | Cost of one more right answer |
|---|---|---|---|---|
| Pooled | 10% | $0.000553 | 4,418 | $0.0226 |
| Pooled | 25% | $0.00138 | 2,621 | $0.0381 |
| Pooled | 50% | $0.00277 | 696 | $0.144 |
| Pooled | 75% | $0.00415 | 244 | $0.410 |
| Pooled | 100% | $0.00553 | 0 | more money buys nothing |
| MMLU-Pro | 10% | $0.000457 | 4,906 | $0.0204 |
| MMLU-Pro | 25% | $0.00114 | 3,171 | $0.0315 |
| MMLU-Pro | 50% | $0.00228 | 1,153 | $0.0867 |
| MMLU-Pro | 75% | $0.00343 | 244 | $0.410 |
| MMLU-Pro | 100% | $0.00457 | 0 | more money buys nothing |
| LiveCodeBench | 10% | $0.00174 | 696 | $0.144 |
| LiveCodeBench | 25% | $0.00436 | 363 | $0.275 |
| LiveCodeBench | 50% | $0.00871 | 266 | $0.376 |
| LiveCodeBench | 75% | $0.0131 | 76 | $1.31 |
| LiveCodeBench | 100% | $0.0174 | 0 | more money buys nothing |
<!-- shadow wide end -->

`steps` and `shadow_prices`. A step is worth its price at a budget only if one more right answer costs less through the step than the best mix pays for one more right answer at that budget. That second price is the shadow price. Costs here are list prices.

- **The last step of Opus is the only step with a measured gain.** From `opus-med` to `opus-xhigh` quality rises by 0.58 points [0.18, 1.00] and cost by 41%. One more right answer costs $0.28 through this step.
- **That is dearer than the mix's price at every budget up to 50%.** With seven arms the best mix pays $0.023 for one more right answer at 10%, $0.038 at 25%, $0.14 at 50%, and $0.41 at 75%. So `xhigh` earns its price only near the top, where the budget is three quarters of Opus's cost or more.
- **From `opus-low` to `opus-med` the data shows no gain**: +0.25 points [-0.13, 0.63], for 4% more cost.
- **Haiku and Sonnet are as in Gate 2B.** Both intervals include zero. In coding, `sonnet-low` to `sonnet-med` and `opus-low` to `opus-med` buy no right answer at all.

`figures/live/effort_steps.png` puts both on one axis.

### The number: what the new arms add to the menu

<!-- added start -->
| Workload | Budget | Best mix of single arms | Category router | Family router |
|---|---|---|---|---|
| Pooled | 10% | 0.0 [0.0, 0.0] | +0.1 [-0.1, 0.3] | 0.0 [-0.1, 0.1] |
| Pooled | 25% | 0.0 [0.0, 0.2] | +0.9 [0.6, 1.2] | -0.1 [-0.4, 0.4] |
| Pooled | 50% | +0.6 [0.4, 0.9] | +0.7 [0.3, 1.1] | +1.4 [1.0, 1.8] |
| Pooled | 75% | +1.2 [0.8, 1.5] | 0.0 [-0.3, 0.3] | +0.2 [0.0, 0.4] |
| Pooled | 100% | 0.0 [0.0, 0.0] | -0.3 [-0.6, 0.1] | 0.0 [-0.3, 0.1] |
| MMLU-Pro | 10% | 0.0 [0.0, 0.1] | 0.0 [-0.1, 0.2] | 0.0 [-0.1, 0.1] |
| MMLU-Pro | 25% | 0.0 [0.0, 0.2] | +0.7 [0.4, 1.1] | -0.1 [-0.4, 0.3] |
| MMLU-Pro | 50% | +1.0 [0.6, 1.3] | +1.1 [0.7, 1.5] | +0.8 [0.4, 1.3] |
| MMLU-Pro | 75% | +1.2 [0.9, 1.6] | +0.4 [0.0, 0.8] | +1.2 [0.8, 1.6] |
| MMLU-Pro | 100% | 0.0 [0.0, 0.0] | -0.3 [-0.6, 0.1] | 0.0 [-0.3, 0.1] |
| LiveCodeBench | 10% | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| LiveCodeBench | 25% | 0.0 [0.0, 0.0] | -0.1 [-0.2, 0.1] | 0.0 [-0.1, 0.1] |
| LiveCodeBench | 50% | 0.0 [0.0, 0.1] | 0.0 [-0.3, 0.4] | 0.0 [-0.2, 0.2] |
| LiveCodeBench | 75% | 0.0 [-0.1, 0.3] | -0.2 [-0.6, 0.2] | 0.0 [-0.3, 0.3] |
| LiveCodeBench | 100% | 0.0 [0.0, 0.1] | -0.2 [-0.6, 0.2] | -0.2 [-0.6, 0.3] |
<!-- added end -->

`number`, `at_50pct`, `menu_difference`. Each cell is a router on `wide` minus the same router on `claude5`, on the same splits.

- **The number is 0.00 points [-0.03, 0.15] at 25%.** The best mix of seven arms is the best mix of five there. At a quarter of Opus's cost the mix lies between Haiku and Sonnet, and no Opus arm is part of it.
- **At 50% the new arms add 0.65 points [0.43, 0.92] to the best mix, and at 75% they add 1.15 points [0.82, 1.51].** The mix of five had to blend Sonnet with `opus-xhigh` there. Now it has Opus at two thirds of the price.
- **At 10% and at 100% they add nothing.**
- **The number cannot be negative.** The best mix is chosen with hindsight on the scored side, and a larger menu can never lower it. The plan says so. The interval says how large the difference is, not which sign it has.
- **The routers have no such floor, and the category router does gain at 25%.** On `wide` it is 0.90 points [0.58, 1.25] better than on `claude5` at 25% and 0.72 points [0.33, 1.14] better at 50%. The family router is 1.39 points [0.96, 1.84] better at 50% and no different at 25%.
- **All of it comes from MMLU-Pro.** In LiveCodeBench alone no cell differs from zero.

`figures/live/effort_frontier.png` shows the frontier with both menus.

### Routers on the wide menu

<!-- frontier wide start -->
| Workload | Budget | Best mix | Category router | Its gain, points | Family router's gain, points | Oracle |
|---|---|---|---|---|---|---|
| Pooled | 10% | 86.8% | 87.5% | +0.8 [0.4, 1.2] | +0.1 [-0.1, 0.2] | 96.0% |
| Pooled | 25% | 88.6% | 90.2% | +1.6 [1.0, 2.1] | +0.4 [0.2, 0.7] | 96.0% |
| Pooled | 50% | 91.3% | 92.6% | +1.2 [0.8, 1.7] | +1.3 [1.0, 1.7] | 96.0% |
| Pooled | 75% | 93.5% | 93.2% | -0.3 [-0.7, 0.1] | 0.0 [-0.2, 0.3] | 96.0% |
| Pooled | 100% | 94.0% | 93.2% | -0.7 [-1.1, -0.3] | 0.0 [-0.3, 0.1] | 96.0% |
| MMLU-Pro | 10% | 86.5% | 87.1% | +0.6 [0.2, 1.0] | -0.1 [-0.3, 0.0] | 95.9% |
| MMLU-Pro | 25% | 88.5% | 89.4% | +0.9 [0.3, 1.4] | -0.3 [-0.5, -0.1] | 96.0% |
| MMLU-Pro | 50% | 91.5% | 92.1% | +0.6 [0.2, 1.1] | -0.2 [-0.3, -0.1] | 96.0% |
| MMLU-Pro | 75% | 93.4% | 93.0% | -0.4 [-0.8, 0.1] | -0.1 [-0.2, 0.0] | 96.0% |
| MMLU-Pro | 100% | 93.8% | 93.1% | -0.7 [-1.2, -0.3] | 0.0 [-0.3, 0.1] | 96.0% |
| LiveCodeBench | 10% | 91.5% | 91.0% | -0.4 [-1.1, 0.3] | -0.2 [-0.8, 0.2] | 96.5% |
| LiveCodeBench | 25% | 92.8% | 92.6% | -0.2 [-0.8, 0.5] | -0.4 [-0.8, 0.0] | 96.5% |
| LiveCodeBench | 50% | 94.3% | 94.1% | -0.1 [-0.8, 0.5] | -0.4 [-0.9, 0.0] | 96.5% |
| LiveCodeBench | 75% | 95.0% | 95.0% | 0.0 [-0.8, 0.7] | -0.3 [-0.8, 0.0] | 96.5% |
| LiveCodeBench | 100% | 95.7% | 95.1% | -0.6 [-1.4, 0.0] | -0.2 [-0.9, 0.2] | 96.5% |
<!-- frontier wide end -->

<!-- picks start -->
| Category | Tasks | `haiku-med` | `haiku-high` | `sonnet-low` | `sonnet-med` | `opus-low` | `opus-med` | `opus-xhigh` | Sent to at 25% (share) | Sent to at 50% (share) |
|---|---|---|---|---|---|---|---|---|---|---|
| MMLU-Pro, biology | 238 | 94% | 95% | 95% | 96% | 97% | 97% | 99% | `haiku-high` (48%) | `opus-xhigh` (54%) |
| MMLU-Pro, business | 262 | 88% | 89% | 90% | 92% | 95% | 96% | 97% | `haiku-high` (26%) | `opus-xhigh` (68%) |
| MMLU-Pro, chemistry | 377 | 91% | 90% | 92% | 93% | 93% | 92% | 93% | `haiku-med` (74%) | `sonnet-med` (33%) |
| MMLU-Pro, computer science | 135 | 88% | 91% | 92% | 91% | 96% | 96% | 96% | `opus-med` (45%) | `opus-med` (72%) |
| MMLU-Pro, economics | 281 | 88% | 88% | 91% | 91% | 94% | 95% | 95% | `opus-med` (37%) | `opus-med` (52%) |
| MMLU-Pro, engineering | 322 | 82% | 84% | 86% | 86% | 90% | 91% | 92% | `haiku-high` (70%) | `opus-med` (44%) |
| MMLU-Pro, health | 272 | 79% | 79% | 83% | 84% | 89% | 90% | 90% | `opus-med` (50%) | `opus-med` (58%) |
| MMLU-Pro, history | 125 | 78% | 76% | 78% | 78% | 85% | 85% | 85% | `haiku-med` (40%) | `opus-low` (38%) |
| MMLU-Pro, law | 367 | 75% | 72% | 79% | 80% | 89% | 89% | 90% | `opus-low` (45%) | `opus-low` (46%) |
| MMLU-Pro, math | 451 | 95% | 94% | 95% | 95% | 96% | 95% | 97% | `haiku-med` (77%) | `haiku-med` (44%) |
| MMLU-Pro, other | 307 | 78% | 78% | 85% | 87% | 92% | 92% | 93% | `opus-low` (62%) | `opus-low` (52%) |
| MMLU-Pro, philosophy | 165 | 80% | 80% | 87% | 88% | 91% | 93% | 91% | `opus-med` (40%) | `opus-med` (62%) |
| MMLU-Pro, physics | 433 | 90% | 90% | 93% | 93% | 96% | 97% | 96% | `haiku-med` (28%) | `opus-med` (48%) |
| MMLU-Pro, psychology | 265 | 84% | 85% | 88% | 89% | 94% | 94% | 94% | `opus-low` (83%) | `opus-low` (73%) |
| LiveCodeBench, easy | 294 | 99% | 99% | 99% | 99% | 99% | 99% | 99% | `haiku-med` (77%) | `haiku-med` (77%) |
| LiveCodeBench, medium | 358 | 92% | 94% | 96% | 96% | 96% | 96% | 96% | `haiku-high` (88%) | `haiku-high` (73%) |
| LiveCodeBench, hard | 315 | 79% | 81% | 86% | 86% | 90% | 90% | 91% | `haiku-high` (58%) | `haiku-high` (41%) |
<!-- picks end -->

<!-- curse start -->
| Workload | Budget | Planned | Delivered | Gap, points | Overspend |
|---|---|---|---|---|---|
| Pooled | 10% | 88.9% | 87.4% | +1.5 | +0.6% |
| Pooled | 25% | 91.7% | 90.1% | +1.6 | +0.2% |
| Pooled | 50% | 93.6% | 92.5% | +1.1 | +0.4% |
| Pooled | 75% | 94.1% | 93.2% | +0.9 | -2.8% |
| Pooled | 100% | 94.1% | 93.2% | +0.9 | -24.6% |
| MMLU-Pro | 10% | 88.5% | 87.0% | +1.5 | +0.6% |
| MMLU-Pro | 25% | 91.0% | 89.3% | +1.7 | +0.2% |
| MMLU-Pro | 50% | 93.2% | 92.0% | +1.3 | +0.2% |
| MMLU-Pro | 75% | 94.0% | 93.0% | +1.0 | -3.1% |
| MMLU-Pro | 100% | 94.0% | 93.1% | +0.9 | -24.6% |
| LiveCodeBench | 10% | 91.9% | 91.0% | +0.9 | +0.6% |
| LiveCodeBench | 25% | 93.5% | 92.5% | +1.0 | -0.1% |
| LiveCodeBench | 50% | 94.8% | 94.0% | +0.8 | -0.6% |
| LiveCodeBench | 75% | 95.5% | 94.9% | +0.6 | -6.3% |
| LiveCodeBench | 100% | 95.7% | 95.1% | +0.6 | -24.6% |
<!-- curse end -->

`frontiers` (menu `wide`), `picks`, `optimizers_curse`. The protocol is Gate 2B's: 60 splits, 30% fitted, pooled weights, the same bootstrap.

- **With seven arms the category router gains 1.60 points [1.04, 2.14] over the best mix at 25%.** It gets 90.2% right where the mix gets 88.6%. With five arms the gain was 0.71 points. At 50% it gains 1.24 points [0.81, 1.69].
- **With enough money for Opus everywhere, still do not route.** At 100% the category router is 0.74 points worse [-1.14, -0.32] than the best mix.
- **The family router gains 0.44 points [0.19, 0.67] at 25% and 1.34 [1.00, 1.66] at 50%.**
- **Where the tasks go at 25%.** Law, psychology, and "other" go mostly to `opus-low`. Health, economics, computer science, and philosophy go mostly to `opus-med`. Math, chemistry, and all coding tasks stay with Haiku. `opus-xhigh` is the main choice of no category at 25%, and of biology and business at 50%.
- **Planned against delivered.** At 25% the category plan promises 91.7% on the fitted side and delivers 90.1% on the held-out side.
- **Inside LiveCodeBench alone no router gains anything,** as in Gate 2B.

### The oracle on the wide menu, on one sample and on two

<!-- two samples wide start -->
| Budget | Oracle on its own answers | On second answers | Its luck, points | The router's, points | Oracle over the best mix on second answers, points |
|---|---|---|---|---|---|
| 10% | 96.4% | 91.1% | +5.3 [3.7, 7.0] | +2.3 [0.9, 4.0] | +6.1 [4.3, 8.0] |
| 25% | 96.5% | 91.1% | +5.4 [3.8, 7.2] | +1.6 [0.2, 3.1] | +3.2 [1.3, 5.2] |
| 50% | 96.5% | 91.1% | +5.4 [3.8, 7.2] | +1.2 [0.1, 2.5] | 0.0 [-1.7, 1.7] |
| 75% | 96.5% | 91.1% | +5.4 [3.8, 7.2] | +1.2 [0.1, 2.4] | -2.5 [-4.2, -0.9] |
| 100% | 96.5% | 91.1% | +5.4 [3.8, 7.2] | +1.2 [0.1, 2.4] | -2.9 [-4.6, -1.3] |
<!-- two samples wide end -->

`two_samples`: the 828 tasks that every arm answered twice, 128 calibration and 700 evaluation tasks.

- **The oracle is as lucky with seven arms as with five.** At 25% it reaches 96.5% on the answers it was built on and 91.1% when the same choices are scored on second answers. That is 5.4 points of luck [3.8, 7.2].
- **On second answers it holds 3.2 points [1.3, 5.2] over the best mix at 25%, and nothing at 50%** (0.0 [-1.7, 1.7]). At 75% and 100% it is 2.5 and 2.9 points worse than the mix.

### Noise, calibration, and refusals of the new arms

<!-- noise start -->
| Arm | Family | Tasks | Correctness changed | Right, first answer | Right, second answer |
|---|---|---|---|---|---|
| `opus-low` | MMLU-Pro | 628 | 1.8% [1.0%, 3.1%] | 92.7% | 92.8% |
| `opus-med` | MMLU-Pro | 628 | 1.4% [0.8%, 2.7%] | 93.5% | 93.6% |
| `opus-low` | LiveCodeBench | 200 | 0.0% [0.0%, 1.9%] | 93.5% | 93.5% |
| `opus-med` | LiveCodeBench | 200 | 0.0% [0.0%, 1.9%] | 93.5% | 93.5% |
<!-- noise end -->

<!-- calibration start -->
| Arm | opus-low | opus-med |
|---|---|---|
| MMLU-Pro: tasks | 128 | 128 |
| MMLU-Pro: quality | 95.3% [90.2%, 97.8%] | 94.5% [89.1%, 97.3%] |
| MMLU-Pro: thinking tokens, mean | 48 | 56 |
| MMLU-Pro: list cost, mean | $0.00270 | $0.00290 |
| MMLU-Pro: cut off by `max_tokens` | 0.00% | 0.00% |
| MMLU-Pro: refused | 0.00% | 0.00% |
| LiveCodeBench: tasks | 88 | 88 |
| LiveCodeBench: quality | 95.5% [88.9%, 98.2%] | 95.5% [88.9%, 98.2%] |
| LiveCodeBench: thinking tokens, mean | 68 | 102 |
| LiveCodeBench: list cost, mean | $0.0162 | $0.0168 |
| LiveCodeBench: cut off by `max_tokens` | 0.00% | 0.00% |
| LiveCodeBench: refused | 0.00% | 0.00% |
<!-- calibration end -->

<!-- refusals start -->
| Arm | Run | Family | Answers | Refused | Cut off |
|---|---|---|---|---|---|
| `opus-low` | d0 | LiveCodeBench | 88 | 0 | 0 |
| `opus-low` | d0 | MMLU-Pro | 256 | 0 | 0 |
| `opus-low` | d1 | LiveCodeBench | 967 | 0 | 0 |
| `opus-low` | d1 | MMLU-Pro | 4,000 | 2 | 0 |
| `opus-low` | d2 | LiveCodeBench | 200 | 0 | 0 |
| `opus-low` | d2 | MMLU-Pro | 500 | 0 | 0 |
| `opus-med` | d0 | LiveCodeBench | 88 | 0 | 0 |
| `opus-med` | d0 | MMLU-Pro | 256 | 0 | 0 |
| `opus-med` | d1 | LiveCodeBench | 967 | 0 | 0 |
| `opus-med` | d1 | MMLU-Pro | 4,000 | 2 | 0 |
| `opus-med` | d2 | LiveCodeBench | 200 | 0 | 0 |
| `opus-med` | d2 | MMLU-Pro | 500 | 0 | 0 |
<!-- refusals end -->

`noise`, `calibration`, `refusals`.

- **Opus at these efforts is steady.** Asked twice, `opus-low` changes between right and wrong on 1.8% of 628 MMLU-Pro tasks and `opus-med` on 1.4%. On 200 coding tasks neither changed once.
- **The calibration looked like the main run.** On the 216 calibration tasks both arms were right on about 95% in each family, none of 688 answers was refused or cut off, and the projection fit under the cap.
- **Four answers were refused, on two questions.** `mmlu_pro:6004` and `mmlu_pro:8620`, each by both new arms. Gate 2B's arms were refused on the same two: all five on the first and three on the second. The refusal rule stopped no arm, so both stay in `wide`.

### The money rule

The plan says: stop and ask if what is spent plus the rest at the measured means goes above the cap. It was applied after the calibration and again after block 1 of the main run.

<!-- money after calibration start -->
| Number | Value |
|---|---|
| Spent | $2.20 |
| Gate total at the measured means | $33.49 |
| Gate total with the safety factor of 1.5 | $44.68 |
| Cap | $50.00 |
| Both arms fit | yes |
| Arms that the refusal rule takes out | none |
<!-- money after calibration end -->

<!-- money after block 1 start -->
| Number | Value |
|---|---|
| Spent | $8.51 |
| Gate total at the measured means | $32.39 |
| Gate total with the safety factor of 1.5 | $40.82 |
| Cap | $50.00 |
| Both arms fit | yes |
| Arms that the refusal rule takes out | none |
<!-- money after block 1 end -->

## Part B. What is the router worth in money?

No request was sent for this part. Gate 2B measured the gain of a router in points at equal cost. Part B reads the same two frontiers the other way: at the quality the router delivers for a budget, how much does the best mix of single arms have to pay? The saving is 1 minus what the router pays over what the mix pays, in each of the 60 splits, on the same held-out tasks. `live/saving`, `rows`.

<!-- saving claude5 start -->
| Workload | Router | Budget | Saving, 95% interval | The mix pays, share of `opus-xhigh` | Splits where the mix reaches the quality | The same in points at equal cost |
|---|---|---|---|---|---|---|
| Pooled | category | 10% | 35.6% [16.4%, 50.4%] | 15.7% | 60 of 60 | +0.7 [0.3, 1.2] |
| Pooled | category | 25% | 19.4% [6.0%, 32.9%] | 31.2% | 60 of 60 | +0.7 [0.2, 1.2] |
| Pooled | category | 50% | 26.2% [15.5%, 34.2%] | 67.8% | 60 of 60 | +1.2 [0.6, 1.7] |
| Pooled | category | 75% | 15.2% [7.7%, 21.0%] | 88.5% | 60 of 60 | +0.9 [0.4, 1.3] |
| Pooled | category | 100% | 4.2% [-3.2%, 11.0%] | 92.8% | 60 of 60 | -0.5 [-0.9, -0.1] |
| Pooled | family | 10% | 9.2% [-15.9%, 21.4%] | 11.1% | 60 of 60 | +0.1 [-0.1, 0.3] |
| Pooled | family | 25% | 14.8% [3.6%, 22.6%] | 29.4% | 60 of 60 | +0.5 [0.2, 0.9] |
| Pooled | family | 50% | 15.4% [8.3%, 19.8%] | 59.1% | 60 of 60 | +0.6 [0.4, 0.8] |
| Pooled | family | 75% | 17.3% [15.0%, 19.4%] | 90.7% | 60 of 60 | +1.0 [0.8, 1.3] |
| Pooled | family | 100% | 0.2% [-0.9%, 4.2%] | 99.9% | 60 of 60 | 0.0 [-0.1, 0.0] |
| MMLU-Pro | category | 10% | 28.5% [5.7%, 46.5%] | 14.2% | 60 of 60 | +0.6 [0.2, 1.0] |
| MMLU-Pro | category | 25% | 5.4% [-10.4%, 21.4%] | 26.6% | 60 of 60 | +0.2 [-0.3, 0.7] |
| MMLU-Pro | category | 50% | 12.8% [-3.7%, 24.4%] | 57.5% | 60 of 60 | +0.5 [0.0, 1.0] |
| MMLU-Pro | category | 75% | 8.7% [0.6%, 15.5%] | 82.3% | 60 of 60 | +0.5 [0.1, 0.9] |
| MMLU-Pro | category | 100% | 1.0% [-6.3%, 7.6%] | 92.8% | 60 of 60 | -0.5 [-1.0, -0.1] |
| MMLU-Pro | family | 10% | -5.7% [-37.6%, 7.1%] | 9.5% | 60 of 60 | -0.1 [-0.3, 0.0] |
| MMLU-Pro | family | 25% | -4.3% [-17.2%, 3.5%] | 24.0% | 60 of 60 | -0.1 [-0.4, 0.1] |
| MMLU-Pro | family | 50% | -2.8% [-15.1%, 5.3%] | 48.7% | 60 of 60 | -0.1 [-0.3, 0.1] |
| MMLU-Pro | family | 75% | -0.9% [-4.2%, 1.4%] | 74.4% | 60 of 60 | 0.0 [-0.2, 0.1] |
| MMLU-Pro | family | 100% | 0.0% [0.0%, 0.0%] | 100.0% | 60 of 60 | 0.0 [0.0, 0.0] |
| LiveCodeBench | category | 10% | -23.2% [-46.7%, 16.8%] | 8.3% | 60 of 60 | -0.4 [-1.1, 0.3] |
| LiveCodeBench | category | 25% | -16.2% [-91.3%, 34.5%] | 23.3% | 60 of 60 | -0.2 [-0.7, 0.6] |
| LiveCodeBench | category | 50% | -11.4% [-67.7%, 25.2%] | 47.3% | 60 of 60 | -0.1 [-0.8, 0.5] |
| LiveCodeBench | category | 75% | 11.2% [-38.7%, 39.9%] | 83.2% | 60 of 60 | +0.2 [-0.7, 0.9] |
| LiveCodeBench | category | 100% | 8.1% [-42.1%, 34.8%] | 87.8% | 60 of 60 | -0.4 [-1.3, 0.2] |
| LiveCodeBench | family | 10% | -10.4% [-28.2%, 4.0%] | 9.2% | 60 of 60 | -0.2 [-0.8, 0.2] |
| LiveCodeBench | family | 25% | -27.6% [-94.6%, 11.0%] | 21.0% | 60 of 60 | -0.4 [-0.8, 0.0] |
| LiveCodeBench | family | 50% | -25.2% [-80.4%, 1.4%] | 41.6% | 60 of 60 | -0.4 [-0.9, 0.0] |
| LiveCodeBench | family | 75% | -14.6% [-42.5%, 2.9%] | 67.0% | 60 of 60 | -0.2 [-0.8, 0.1] |
| LiveCodeBench | family | 100% | 0.0% [-14.9%, 1.7%] | 99.0% | 60 of 60 | 0.0 [-0.8, 0.2] |
<!-- saving claude5 end -->

How to read it:

- **The number is 19.4% [6.0, 32.9]**, the category router at 25%, pooled. The mix reaches the router's quality in all 60 splits, at 31.2% of Opus's cost on average.
- **The gains in the last column are Gate 2B's,** digit for digit. The largest difference from the rows that Gate 2B stored is 0 (`largest_difference_from_gate_2b`). So this table adds no evidence. It changes the unit.
- **A small gain in points is a large saving,** because the line of the mix is flat between a cheap arm and a dear one: quality rises slowly along it and cost rises fast.
- **The intervals are wide,** and wider than those of the gain, for the same reason. A small change in quality is a large change in the cost the mix needs.
- **At 100% the saving is 4.2% [-3.2, 11.0] although the gain is negative.** The router's frontier ends at 89% of Opus's cost on average. The plan says that it then pays its own lowest cost for its quality, so that a router equal to the mix saves exactly nothing.
- **Inside coding the data shows no saving.** Every interval of LiveCodeBench alone includes zero, and they are very wide. Inside MMLU-Pro the category router saves 28.5% [5.7, 46.5] at 10%, and the intervals at 25% and 50% include zero. As in Gate 2B, most of the pooled result comes from telling the two families apart.

`figures/live/saving.png` shows the pooled savings of both routers.

### The saving on the wide menu

<!-- saving wide start -->
| Workload | Router | Budget | Saving, 95% interval | The mix pays, share of `opus-xhigh` | Splits where the mix reaches the quality | The same in points at equal cost |
|---|---|---|---|---|---|---|
| Pooled | category | 10% | 37.5% [22.1%, 49.7%] | 16.2% | 60 of 60 | +0.8 [0.4, 1.2] |
| Pooled | category | 25% | 36.2% [24.8%, 44.8%] | 39.2% | 60 of 60 | +1.6 [1.0, 2.1] |
| Pooled | category | 50% | 19.5% [13.3%, 25.2%] | 62.2% | 60 of 60 | +1.2 [0.8, 1.7] |
| Pooled | category | 75% | -4.3% [-13.2%, 4.9%] | 69.6% | 60 of 60 | -0.3 [-0.7, 0.1] |
| Pooled | category | 100% | -6.2% [-15.6%, 3.1%] | 70.4% | 60 of 60 | -0.7 [-1.1, -0.3] |
| Pooled | family | 10% | 6.3% [-19.7%, 18.7%] | 10.7% | 60 of 60 | +0.1 [-0.1, 0.2] |
| Pooled | family | 25% | 12.3% [5.3%, 18.3%] | 28.6% | 60 of 60 | +0.4 [0.2, 0.7] |
| Pooled | family | 50% | 20.9% [18.0%, 23.2%] | 63.2% | 60 of 60 | +1.3 [1.0, 1.7] |
| Pooled | family | 75% | 2.6% [-5.6%, 11.8%] | 77.2% | 60 of 60 | 0.0 [-0.2, 0.3] |
| Pooled | family | 100% | 0.2% [-10.0%, 4.9%] | 98.6% | 60 of 60 | 0.0 [-0.3, 0.1] |
| MMLU-Pro | category | 10% | 29.5% [11.3%, 44.5%] | 14.4% | 60 of 60 | +0.6 [0.2, 1.0] |
| MMLU-Pro | category | 25% | 22.4% [8.4%, 33.3%] | 32.3% | 60 of 60 | +0.9 [0.3, 1.4] |
| MMLU-Pro | category | 50% | 10.2% [2.1%, 17.0%] | 55.7% | 60 of 60 | +0.6 [0.2, 1.1] |
| MMLU-Pro | category | 75% | -10.6% [-20.7%, 0.1%] | 65.6% | 60 of 60 | -0.4 [-0.8, 0.1] |
| MMLU-Pro | category | 100% | -12.5% [-23.1%, -1.5%] | 66.9% | 60 of 60 | -0.7 [-1.2, -0.3] |
| MMLU-Pro | family | 10% | -9.2% [-41.1%, 3.9%] | 9.2% | 60 of 60 | -0.1 [-0.3, 0.0] |
| MMLU-Pro | family | 25% | -8.8% [-16.9%, -2.3%] | 23.0% | 60 of 60 | -0.3 [-0.5, -0.1] |
| MMLU-Pro | family | 50% | -3.7% [-7.3%, -0.8%] | 48.2% | 60 of 60 | -0.2 [-0.3, -0.1] |
| MMLU-Pro | family | 75% | -5.0% [-10.5%, -0.3%] | 71.5% | 60 of 60 | -0.1 [-0.2, 0.0] |
| MMLU-Pro | family | 100% | 0.0% [-7.0%, 1.0%] | 99.4% | 60 of 60 | 0.0 [-0.3, 0.1] |
| LiveCodeBench | category | 10% | -24.0% [-47.5%, 13.8%] | 8.3% | 60 of 60 | -0.4 [-1.1, 0.3] |
| LiveCodeBench | category | 25% | -19.4% [-100.2%, 31.6%] | 22.7% | 60 of 60 | -0.2 [-0.8, 0.5] |
| LiveCodeBench | category | 50% | -11.6% [-67.6%, 23.9%] | 46.4% | 60 of 60 | -0.1 [-0.8, 0.5] |
| LiveCodeBench | category | 75% | 5.5% [-47.4%, 35.8%] | 75.4% | 60 of 60 | 0.0 [-0.8, 0.7] |
| LiveCodeBench | category | 100% | 4.6% [-49.3%, 34.0%] | 79.4% | 60 of 60 | -0.6 [-1.4, 0.0] |
| LiveCodeBench | family | 10% | -10.6% [-28.4%, 3.7%] | 9.2% | 60 of 60 | -0.2 [-0.8, 0.2] |
| LiveCodeBench | family | 25% | -28.1% [-95.5%, 11.2%] | 20.9% | 60 of 60 | -0.4 [-0.8, 0.0] |
| LiveCodeBench | family | 50% | -27.2% [-81.6%, -1.3%] | 40.7% | 60 of 60 | -0.4 [-0.9, 0.0] |
| LiveCodeBench | family | 75% | -16.9% [-45.2%, 1.0%] | 65.1% | 60 of 60 | -0.3 [-0.8, 0.0] |
| LiveCodeBench | family | 100% | -3.5% [-29.3%, 9.0%] | 92.7% | 60 of 60 | -0.2 [-0.9, 0.2] |
<!-- saving wide end -->

`live/effort` `frontiers`, menu `wide`. The same reading on seven arms.

- **With seven arms the category router saves 36.2% [24.8, 44.8] at 25%.** The best mix needs 39.2% of Opus's cost for the quality that the router reaches at 25%. At 10% the saving is 37.5% [22.1, 49.7], and at 50% it is 19.5% [13.3, 25.2].
- **At 75% and above it saves nothing**: -4.3% [-13.2, 4.9] at 75%.
- **The family router saves 12.3% [5.3, 18.3] at 25% and 20.9% [18.0, 23.2] at 50%.**
- **Inside LiveCodeBench the data still shows no saving,** and the intervals are very wide. Inside MMLU-Pro the category router saves 22.4% [8.4, 33.3] at 25%.

## Part C. Can the cheap call say when to escalate?

No request was sent for this part either. Every task goes to the probe `haiku-med` first, and the probe is always paid. The policy then keeps the probe's answer, or pays one stronger arm as well and takes that arm's answer. It decides from the probe's own response: its token counts, whether it thought, whether it was cut off, whether an answer could be read, and for coding the outcome of the task's own example tests on the probe's code. A grade is never a signal. Predictions are fitted on 30% of the tasks, and the choice is Gate 1's dual rule on them. `live/escalation`.

### The number and the controls

<!-- policies start -->
| Policy | 10% | 25% | 50% | 75% | 100% |
|---|---|---|---|---|---|
| **Escalation router (logistic regression, primary)** | +0.3 [0.0, 0.6] | +0.4 [0.0, 0.7] | +0.1 [-0.2, 0.4] | +0.1 [-0.2, 0.4] | +0.1 [-0.2, 0.4] |
| Gradient boosting | +0.1 (-0.3 to +0.5) | 0.0 (-0.4 to +0.4) | -0.4 (-1.0 to 0.0) | -0.6 (-1.1 to -0.1) | -0.8 (-1.4 to -0.2) |
| Category and thinking level | +0.1 (-0.3 to +0.4) | 0.0 (-0.4 to +0.3) | -0.4 (-0.6 to -0.1) | -0.3 (-0.6 to 0.0) | -0.1 (-0.5 to +0.2) |
| Two probes | -0.5 (-1.0 to -0.1) | +0.5 (+0.1 to +0.8) | +0.2 (-0.2 to +0.5) | +0.2 (-0.2 to +0.5) | +0.1 (-0.2 to +0.5) |
| Control: category router, probe paid | -0.2 (-0.3 to 0.0) | -0.2 (-0.3 to -0.1) | -0.2 (-0.4 to -0.1) | -0.1 (-0.2 to -0.1) | 0.0 (0.0 to 0.0) |
| Control: signals shuffled | -0.2 (-0.5 to +0.1) | -0.3 (-0.6 to -0.1) | -0.4 (-0.8 to -0.2) | -0.1 (-0.5 to +0.1) | +0.2 (-0.1 to +0.7) |
| Control: escalation at random | -0.8 (-1.2 to -0.5) | -1.2 (-1.5 to -0.9) | -1.3 (-1.7 to -1.0) | -0.7 (-1.2 to -0.3) | -0.7 (-1.5 to -0.1) |
<!-- policies end -->

- **The number is +0.37 points [0.05, 0.73] at 25%.** The escalation router gets 89.7% right, the category router 89.4%, the best mix 88.6% (`number`). Over the best mix the escalation router gains 1.08 points [0.59, 1.54].
- **At 50% it is +0.10 [-0.21, 0.41], and at 75% and 100% the same.** No gain is shown there. At 10% the gain is 0.32 [-0.01, 0.65].
- **The controls say that the gain at 25% comes from the signals.** Paying the probe and not using it costs 0.24 points. The same router with every task's signals swapped for those of another task of its family loses 0.33 points, so it does not even win back the probe. Escalating at random loses 1.21.
- **The secondary predictors are not the result.** Gradient boosting and the table by thinking level gain nothing at 25% and lose at 50%. Two probes gain 0.45 points at 25% and lose 0.54 at 10%, where two probes are too dear. They are reported with their spread only, as the plan says.

`figures/live/escalation.png` shows all of them at 25% and 50%.

### Every budget and each family

<!-- levels start -->
| Workload | Budget | Escalation router | Category router | Best mix | Minus the category router, points | Minus the best mix, points |
|---|---|---|---|---|---|---|
| Pooled | 10% | 87.8% | 87.5% | 86.8% | +0.3 [0.0, 0.6] | +1.0 [0.6, 1.5] |
| Pooled | 25% | 89.7% | 89.4% | 88.6% | +0.4 [0.0, 0.7] | +1.1 [0.6, 1.5] |
| Pooled | 50% | 92.0% | 91.9% | 90.7% | +0.1 [-0.2, 0.4] | +1.3 [0.8, 1.8] |
| Pooled | 75% | 93.3% | 93.2% | 92.3% | +0.1 [-0.2, 0.4] | +1.0 [0.6, 1.3] |
| Pooled | 100% | 93.6% | 93.5% | 94.0% | +0.1 [-0.2, 0.4] | -0.4 [-0.7, -0.2] |
| MMLU-Pro | 10% | 87.4% | 87.1% | 86.5% | +0.3 [-0.1, 0.6] | +0.8 [0.4, 1.3] |
| MMLU-Pro | 25% | 89.1% | 88.7% | 88.5% | +0.4 [0.0, 0.7] | +0.6 [0.0, 1.0] |
| MMLU-Pro | 50% | 91.1% | 91.0% | 90.5% | +0.1 [-0.2, 0.5] | +0.6 [0.1, 1.1] |
| MMLU-Pro | 75% | 92.6% | 92.6% | 92.2% | 0.0 [-0.3, 0.3] | +0.5 [0.1, 0.8] |
| MMLU-Pro | 100% | 93.4% | 93.3% | 93.8% | +0.1 [-0.2, 0.4] | -0.4 [-0.7, -0.2] |
| LiveCodeBench | 10% | 92.6% | 91.0% | 91.5% | +1.6 [0.6, 2.4] | +1.1 [0.0, 2.2] |
| LiveCodeBench | 25% | 94.3% | 92.6% | 92.8% | +1.6 [0.6, 2.6] | +1.5 [0.7, 2.4] |
| LiveCodeBench | 50% | 95.1% | 94.1% | 94.3% | +0.9 [0.2, 1.7] | +0.8 [0.1, 1.6] |
| LiveCodeBench | 75% | 95.4% | 95.2% | 95.0% | +0.2 [-0.6, 1.0] | +0.4 [-0.2, 1.1] |
| LiveCodeBench | 100% | 95.4% | 95.3% | 95.7% | +0.1 [-0.7, 0.8] | -0.3 [-1.0, 0.3] |
<!-- levels end -->

Each family alone, against the category router of that family:

<!-- policies mmlu start -->
| Policy | 10% | 25% | 50% | 75% | 100% |
|---|---|---|---|---|---|
| **Escalation router (logistic regression, primary)** | +0.3 [-0.1, 0.6] | +0.4 [0.0, 0.7] | +0.1 [-0.2, 0.5] | 0.0 [-0.3, 0.3] | +0.1 [-0.2, 0.4] |
| Gradient boosting | +0.1 (-0.4 to +0.5) | 0.0 (-0.4 to +0.5) | -0.3 (-0.9 to +0.2) | -0.5 (-0.9 to -0.1) | -0.8 (-1.4 to -0.2) |
| Category and thinking level | +0.2 (-0.3 to +0.5) | +0.1 (-0.2 to +0.4) | -0.2 (-0.5 to +0.1) | -0.3 (-0.5 to 0.0) | -0.1 (-0.5 to +0.1) |
| Two probes | -0.1 (-0.5 to +0.3) | +0.6 (+0.2 to +0.9) | +0.2 (-0.2 to +0.6) | +0.1 (-0.2 to +0.3) | +0.1 (-0.2 to +0.6) |
| Control: category router, probe paid | -0.2 (-0.3 to +0.1) | -0.2 (-0.4 to 0.0) | -0.2 (-0.3 to -0.2) | -0.2 (-0.2 to -0.1) | 0.0 (-0.1 to 0.0) |
| Control: signals shuffled | -0.2 (-0.5 to +0.2) | -0.3 (-0.5 to 0.0) | -0.4 (-0.8 to 0.0) | -0.3 (-0.5 to 0.0) | +0.2 (-0.1 to +0.8) |
| Control: escalation at random | -0.8 (-1.2 to -0.4) | -1.1 (-1.4 to -0.8) | -1.4 (-1.8 to -1.1) | -1.1 (-1.3 to -0.8) | -0.6 (-1.3 to +0.1) |
<!-- policies mmlu end -->

<!-- policies code start -->
| Policy | 10% | 25% | 50% | 75% | 100% |
|---|---|---|---|---|---|
| **Escalation router (logistic regression, primary)** | +1.6 [0.6, 2.4] | +1.6 [0.6, 2.6] | +0.9 [0.2, 1.7] | +0.2 [-0.6, 1.0] | +0.1 [-0.7, 0.8] |
| Gradient boosting | +1.1 (0.0 to +2.1) | +1.2 (0.0 to +2.5) | +0.8 (-0.1 to +1.6) | -0.1 (-1.1 to +0.6) | -0.2 (-1.2 to +0.5) |
| Category and thinking level | 0.0 (-0.4 to +0.5) | +0.2 (-0.4 to +0.6) | +0.4 (0.0 to +0.7) | +0.4 (0.0 to +0.8) | +0.3 (0.0 to +0.7) |
| Two probes | not feasible | +2.0 (+1.0 to +3.2) | +1.2 (+0.3 to +1.9) | +0.3 (-0.7 to +1.0) | +0.2 (-0.7 to +0.9) |
| Control: category router, probe paid | -0.4 (-0.7 to -0.1) | -0.5 (-1.0 to -0.2) | -0.3 (-0.4 to -0.2) | -0.1 (-0.2 to 0.0) | 0.0 (0.0 to 0.0) |
| Control: signals shuffled | -0.1 (-0.7 to +0.3) | -0.3 (-0.9 to +0.6) | -0.2 (-0.7 to +0.3) | -0.2 (-0.7 to +0.4) | -0.1 (-0.9 to +0.5) |
| Control: escalation at random | -0.5 (-0.9 to -0.1) | -1.0 (-1.6 to 0.0) | -1.5 (-2.4 to -0.6) | -2.3 (-3.3 to -1.2) | -2.3 (-3.6 to -1.3) |
<!-- policies code end -->

**Coding carries the result.** There the router gains 1.6 points at 10% and at 25%, and 0.9 points at 50%, each with an interval above zero. In multiple choice it gains 0.4 points [0.0, 0.7] at 25% and nothing that can be measured elsewhere. The pooled workload weighs MMLU-Pro 11,904 to 967, so the pooled number is close to the one of MMLU-Pro.

### One price set on the fitted side

The gate's prompt also says that the price of money is set on the fitted side to meet the budget. The number above does not do that: like every router of Gate 2B it sweeps the price and reads the upper envelope on the held-out side at the budget. A rule that could run in a service has to fix one price before it sees the tasks. The plan names the envelope score as the number, because it is the one that is comparable with the category router, and reports the fixed price beside it. **This reading is mine, and it is a point for the reviewer.**

<!-- fixed price start -->
| Workload | Budget asked for | Escalation router | Category router, probe paid | Category router, asked directly |
|---|---|---|---|---|
| Pooled | 10% | 87.7% at 9.8% | 87.1% at 9.3% | 87.2% at 8.9% |
| Pooled | 25% | 89.5% at 24.2% | 88.7% at 22.3% | 88.9% at 21.9% |
| Pooled | 50% | 91.8% at 49.0% | 91.2% at 46.8% | 91.5% at 46.6% |
| Pooled | 75% | 93.2% at 74.8% | 92.8% at 70.1% | 93.0% at 70.7% |
| Pooled | 100% | 93.5% at 90.0% | 93.5% at 92.8% | 93.5% at 89.2% |
| MMLU-Pro | 10% | 87.2% at 9.7% | 86.7% at 9.1% | 86.9% at 9.0% |
| MMLU-Pro | 25% | 88.8% at 23.9% | 88.1% at 22.1% | 88.3% at 22.1% |
| MMLU-Pro | 50% | 90.9% at 48.7% | 90.2% at 45.9% | 90.5% at 46.3% |
| MMLU-Pro | 75% | 92.5% at 73.9% | 92.1% at 69.7% | 92.2% at 68.3% |
| MMLU-Pro | 100% | 93.4% at 96.2% | 93.3% at 93.2% | 93.3% at 92.0% |
| LiveCodeBench | 10% | 92.5% at 10.3% | 90.4% at 7.7% | 90.7% at 7.2% |
| LiveCodeBench | 25% | 93.9% at 24.6% | 90.7% at 12.9% | 91.9% at 17.9% |
| LiveCodeBench | 50% | 94.8% at 47.8% | 92.6% at 31.3% | 92.7% at 26.6% |
| LiveCodeBench | 75% | 95.3% at 65.9% | 94.2% at 57.6% | 95.0% at 67.0% |
| LiveCodeBench | 100% | 95.3% at 69.8% | 95.3% at 86.2% | 95.3% at 80.4% |
<!-- fixed price end -->

With one fixed price the policies do not spend the same. At the 25% budget the escalation router spends 24.2% and gets 89.5% right. The category router spends 21.9% and gets 88.9%. So the escalation router is 0.65 points better there and also 2.3 points of cost dearer, and the two cannot be told apart in this table. That is the reason the envelope score is the number.

### How good the guesses are

<!-- prediction start -->
| Predictor | Family | Option | Right | AUC of "this answer is right" | Brier score | Error of the guessed cost | Its bias |
|---|---|---|---|---|---|---|---|
| Logistic regression | LiveCodeBench | `haiku-med` | 90.0% | 0.915 | 0.034 | 5% | -1.6% |
| Logistic regression | LiveCodeBench | `haiku-high` | 91.3% | 0.927 | 0.048 | 26% | -2.7% |
| Logistic regression | LiveCodeBench | `sonnet-low` | 93.9% | 0.863 | 0.049 | 21% | -0.9% |
| Logistic regression | LiveCodeBench | `sonnet-med` | 93.7% | 0.861 | 0.050 | 21% | -0.9% |
| Logistic regression | LiveCodeBench | `opus-xhigh` | 95.7% | 0.790 | 0.036 | 24% | -0.7% |
| Logistic regression | MMLU-Pro | `haiku-med` | 85.6% | 0.764 | 0.107 | 10% | -0.4% |
| Logistic regression | MMLU-Pro | `haiku-high` | 85.6% | 0.768 | 0.106 | 30% | -1.1% |
| Logistic regression | MMLU-Pro | `sonnet-low` | 88.9% | 0.715 | 0.093 | 33% | +0.3% |
| Logistic regression | MMLU-Pro | `sonnet-med` | 89.2% | 0.718 | 0.090 | 29% | +1.0% |
| Logistic regression | MMLU-Pro | `opus-xhigh` | 93.8% | 0.679 | 0.057 | 57% | -1.5% |
| Category means alone | LiveCodeBench | `haiku-med` | 90.0% | 0.740 | 0.085 | 75% | -0.1% |
| Category means alone | LiveCodeBench | `haiku-high` | 91.3% | 0.757 | 0.075 | 75% | -0.8% |
| Category means alone | LiveCodeBench | `sonnet-low` | 93.9% | 0.741 | 0.055 | 37% | +0.2% |
| Category means alone | LiveCodeBench | `sonnet-med` | 93.7% | 0.744 | 0.056 | 38% | +0.2% |
| Category means alone | LiveCodeBench | `opus-xhigh` | 95.7% | 0.697 | 0.041 | 40% | +0.1% |
| Category means alone | MMLU-Pro | `haiku-med` | 85.6% | 0.623 | 0.121 | 62% | -0.3% |
| Category means alone | MMLU-Pro | `haiku-high` | 85.6% | 0.635 | 0.120 | 66% | -0.6% |
| Category means alone | MMLU-Pro | `sonnet-low` | 88.9% | 0.615 | 0.098 | 50% | -0.2% |
| Category means alone | MMLU-Pro | `sonnet-med` | 89.2% | 0.616 | 0.095 | 47% | -0.1% |
| Category means alone | MMLU-Pro | `opus-xhigh` | 93.8% | 0.608 | 0.058 | 72% | -0.5% |
<!-- prediction end -->

- **The signals say a lot about the probe's own answer in coding.** The AUC of "the probe is right" is 0.92 with the signals and 0.74 from the category alone. In multiple choice it is 0.76 against 0.62.
- **They say less about the strong arm.** For `opus-xhigh` the AUC is 0.79 in coding and 0.68 in multiple choice.
- **The cost of the strong arm is guessed poorly.** The mean absolute error of the guessed cost of `opus-xhigh` is 57% of its mean cost in multiple choice and 24% in coding. From the category alone it is 72% and 40%.

<!-- reliability start -->
| Family | Guessed chance | Held-out answers of all splits | Mean guess | Share right |
|---|---|---|---|---|
| LiveCodeBench | 0% to 10% | 2,575 | 1.3% | 0.0% |
| LiveCodeBench | 10% to 20% | 61 | 13.0% | 0.0% |
| LiveCodeBench | 20% to 30% | 7 | 23.6% | 0.0% |
| LiveCodeBench | 30% to 40% | 1 | 33.6% | 0.0% |
| LiveCodeBench | 40% to 50% | 4 | 46.2% | 100.0% |
| LiveCodeBench | 50% to 60% | 18 | 56.4% | 88.9% |
| LiveCodeBench | 60% to 70% | 55 | 66.7% | 96.4% |
| LiveCodeBench | 70% to 80% | 295 | 76.5% | 89.8% |
| LiveCodeBench | 80% to 90% | 2,799 | 86.9% | 92.2% |
| LiveCodeBench | 90% to 100% | 34,805 | 97.1% | 96.6% |
| MMLU-Pro | 0% to 10% | 0 |  |  |
| MMLU-Pro | 10% to 20% | 10 | 17.5% | 100.0% |
| MMLU-Pro | 20% to 30% | 159 | 26.7% | 52.8% |
| MMLU-Pro | 30% to 40% | 686 | 35.9% | 47.5% |
| MMLU-Pro | 40% to 50% | 2,247 | 45.9% | 45.5% |
| MMLU-Pro | 50% to 60% | 6,024 | 55.7% | 53.5% |
| MMLU-Pro | 60% to 70% | 12,337 | 65.5% | 62.1% |
| MMLU-Pro | 70% to 80% | 21,544 | 75.4% | 75.6% |
| MMLU-Pro | 80% to 90% | 39,309 | 85.7% | 87.3% |
| MMLU-Pro | 90% to 100% | 85,684 | 94.8% | 94.5% |
<!-- reliability end -->

In multiple choice the guesses are close to what happened in every bin that holds many answers. In coding, 2,644 held-out answers got a guess below 40%, and none of them was right. Those are the answers that failed an example test.

### A guarantee

<!-- guarantee start -->
| Family | Tasks the threshold is chosen on | Splits that keep something | Share of held-out tasks kept | Wrong among the kept | Largest in one split | Splits at or below 5% |
|---|---|---|---|---|---|---|
| LiveCodeBench | 145 | 3 of 60 | 4.1% | 3.78% | 4.28% | 60 of 60 |
| MMLU-Pro | 600 | 1 of 60 | 0.3% | 4.86% | 4.86% | 60 of 60 |
<!-- guarantee end -->

The rule keeps the probe's answer only above a threshold that an exact binomial bound certifies on half of the fitted tasks: at most 5% wrong among the kept answers, with 95% confidence over ten sizes. It certified something in 3 of 60 splits for coding and in 1 of 60 for multiple choice. In all other splits it keeps nothing. Where it kept answers, the share of wrong ones on the held-out tasks was 3.8% and 4.9%, and the bound held in all 60 splits, counting the splits that keep nothing.

The reason is the size of the set. Tested at 99.5%, 145 kept answers pass only when none of them is wrong, and the probe is wrong on 10% of the coding tasks. So the guarantee is honest and close to useless on these task counts. It would need more graded tasks or a looser target.

### Why the signal is weak

<!-- why mmlu start -->
| Tenth | Tasks | Thinking tokens of the probe | Right: `haiku-med` | Right: `haiku-high` | Right: `sonnet-low` | Right: `sonnet-med` | Right: `opus-xhigh` | Cost against its own mean: `haiku-med` | Cost against its own mean: `opus-xhigh` | Points per dollar: `haiku-high` | Points per dollar: `sonnet-low` | Points per dollar: `sonnet-med` | Points per dollar: `opus-xhigh` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 400 | 0 to 0 | 94% | 95% | 95% | 95% | 96% | 0.25 | 0.44 | 12,811 | 1,052 | 1,308 | 874 |
| 2 | 400 | 0 to 0 | 93% | 94% | 95% | 95% | 97% | 0.25 | 0.44 | 8,689 | 2,520 | 2,610 | 1,879 |
| 3 | 400 | 0 to 50 | 95% | 96% | 96% | 96% | 97% | 0.26 | 0.43 | 4,274 | 359 | 323 | 888 |
| 4 | 400 | 50 to 96 | 94% | 94% | 95% | 96% | 98% | 0.42 | 0.49 | -3,106 | 326 | 1,717 | 1,441 |
| 5 | 400 | 96 to 142 | 95% | 94% | 93% | 94% | 96% | 0.58 | 0.68 | -7,023 | -1,552 | -715 | 486 |
| 6 | 400 | 143 to 204 | 88% | 87% | 88% | 89% | 94% | 0.77 | 0.87 | -6,906 | -221 | 373 | 1,507 |
| 7 | 400 | 204 to 281 | 82% | 82% | 85% | 84% | 91% | 0.99 | 1.09 | -1,333 | 2,247 | 1,611 | 1,809 |
| 8 | 400 | 281 to 393 | 77% | 77% | 85% | 86% | 91% | 1.28 | 1.22 | 0 | 5,299 | 4,915 | 2,564 |
| 9 | 400 | 394 to 589 | 73% | 75% | 81% | 82% | 90% | 1.73 | 1.55 | 6,010 | 4,620 | 4,410 | 2,373 |
| 10 | 400 | 589 to 7,090 | 65% | 63% | 76% | 75% | 88% | 3.48 | 2.80 | -2,064 | 3,564 | 3,165 | 1,819 |
<!-- why mmlu end -->

<!-- why code start -->
| Tenth | Tasks | Thinking tokens of the probe | Right: `haiku-med` | Right: `haiku-high` | Right: `sonnet-low` | Right: `sonnet-med` | Right: `opus-xhigh` | Cost against its own mean: `haiku-med` | Cost against its own mean: `opus-xhigh` | Points per dollar: `haiku-high` | Points per dollar: `sonnet-low` | Points per dollar: `sonnet-med` | Points per dollar: `opus-xhigh` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 97 | 0 to 0 | 97% | 99% | 98% | 98% | 97% | 0.22 | 0.51 | 6,549 | 284 | 278 | 0 |
| 2 | 97 | 0 to 0 | 95% | 98% | 98% | 99% | 99% | 0.25 | 0.59 | 7,599 | 747 | 972 | 402 |
| 3 | 97 | 0 to 0 | 98% | 99% | 99% | 99% | 99% | 0.24 | 0.54 | 2,991 | 271 | 261 | 111 |
| 4 | 97 | 0 to 0 | 96% | 99% | 98% | 98% | 99% | 0.20 | 0.52 | 10,054 | 550 | 534 | 341 |
| 5 | 97 | 0 to 0 | 96% | 96% | 96% | 96% | 96% | 0.23 | 0.52 | 0 | 0 | 0 | 0 |
| 6 | 97 | 0 to 505 | 95% | 97% | 97% | 97% | 97% | 0.40 | 0.68 | 3,753 | 434 | 420 | 174 |
| 7 | 97 | 507 to 854 | 94% | 93% | 94% | 93% | 94% | 0.69 | 0.93 | -1,157 | 0 | -156 | 0 |
| 8 | 96 | 859 to 1,375 | 84% | 91% | 90% | 89% | 93% | 0.98 | 1.26 | 4,737 | 674 | 508 | 379 |
| 9 | 96 | 1,384 to 3,111 | 85% | 92% | 96% | 95% | 96% | 1.52 | 1.62 | 2,696 | 1,022 | 880 | 369 |
| 10 | 96 | 3,141 to 20,000 | 59% | 50% | 73% | 74% | 88% | 5.30 | 2.86 | -1,436 | 772 | 742 | 564 |
<!-- why code end -->

- **The probe's thinking length does mark the hard tasks.** On MMLU-Pro `haiku-med` gets 94% right in the tenth where it thought least and 65% in the tenth where it thought most. `opus-xhigh` falls from 96% to 88%.
- **The hard tasks are dear for the strong arm too.** `opus-xhigh` costs 0.44 times its mean on the first tenth and 2.80 times on the last.
- **So the return on a dollar changes much less than the accuracy does.** Escalating to `opus-xhigh` buys 870 to 1,880 points per dollar in the first three tenths of MMLU-Pro and 1,820 to 2,560 in the last three. The reviewer's rough number said "flat". Measured on all 4,000 tasks it rises by about a factor of two, while the gap in accuracy rises from 2 points to 23.
- **In coding more than half of the probe's answers have no thinking at all,** so the first five tenths are ties, kept in the manifest's order. The last tenth stands out: the probe gets 59% right there and `opus-xhigh` 88%.

`figures/live/escalation_why.png` shows the three columns for every arm. Its third column leaves `haiku-high` out, because that arm costs about what the probe costs, and its ratio swings off any scale. The CSV and the tables above hold it. **This choice was made after the figure was first drawn on the real data.**

### More and less data, second answers, and the ceiling

<!-- fit shares start -->
| Fitted | 10% | 25% | 50% | 75% | 100% |
|---|---|---|---|---|---|
| 10% | +0.3 (0.0 to +0.5) | +0.3 (0.0 to +0.8) | +0.4 (-0.1 to +1.1) | +1.3 (+0.3 to +2.3) | +1.5 (+0.7 to +2.4) |
| 30% | +0.3 (0.0 to +0.7) | +0.4 (0.0 to +0.7) | +0.1 (-0.3 to +0.4) | +0.1 (-0.2 to +0.4) | +0.1 (-0.4 to +0.5) |
| 50% | +0.4 (0.0 to +0.7) | +0.5 (+0.1 to +0.8) | +0.2 (-0.1 to +0.4) | +0.1 (-0.2 to +0.3) | 0.0 (-0.3 to +0.3) |
| 70% | +0.3 (-0.1 to +0.8) | +0.6 (+0.1 to +1.0) | +0.2 (-0.3 to +0.6) | -0.1 (-0.3 to +0.3) | -0.1 (-0.4 to +0.1) |
<!-- fit shares end -->

With 50% and 70% of the tasks fitted the gain at 25% is 0.47 and 0.55 points. With 10% fitted it is 0.31 at 25%, and 1.3 to 1.5 points at 75% and 100%. That last pair says more about the category router than about escalation: fitted on a tenth of the tasks, the category router is the weak one, as in Gate 2B's learning curve.

<!-- second sample start -->
| Workload | Budget | Held-out tasks with a second answer, mean | Gain, points |
|---|---|---|---|
| Pooled | 10% | 492 | +0.7 (-0.1 to +1.5) |
| Pooled | 25% | 492 | +0.9 (-0.1 to +2.0) |
| Pooled | 50% | 492 | +0.5 (-0.4 to +1.3) |
| Pooled | 75% | 492 | +0.3 (-0.5 to +1.0) |
| Pooled | 100% | 492 | +0.2 (-0.7 to +1.1) |
| MMLU-Pro | 10% | 352 | +0.7 (-0.1 to +1.5) |
| MMLU-Pro | 25% | 352 | +0.8 (0.0 to +1.9) |
| MMLU-Pro | 50% | 352 | +0.7 (-0.4 to +2.1) |
| MMLU-Pro | 75% | 352 | +0.3 (-0.3 to +0.9) |
| MMLU-Pro | 100% | 352 | +0.2 (-0.8 to +1.2) |
| LiveCodeBench | 10% | 141 | +1.5 (-0.5 to +3.2) |
| LiveCodeBench | 25% | 141 | +1.1 (-1.1 to +3.1) |
| LiveCodeBench | 50% | 141 | +0.8 (-1.1 to +2.3) |
| LiveCodeBench | 75% | 141 | +0.3 (-1.5 to +2.2) |
| LiveCodeBench | 100% | 141 | +0.3 (-1.5 to +2.2) |
<!-- second sample end -->

Fitted on first answers and scored on second answers, the gain keeps its sign at every budget: 0.85 points at 25% on the pooled workload. Only about 490 held-out tasks have a second answer, so the spread is wide and includes zero.

<!-- ceiling start -->
| Budget | Oracle, on its own answers | On second answers | Oracle with the probe paid, own answers | On second answers | Best mix on second answers |
|---|---|---|---|---|---|
| 10% | 95.2% | 89.6% | 94.9% | 89.2% | 85.1% |
| 25% | 95.7% | 90.4% | 95.7% | 90.2% | 87.2% |
| 50% | 95.7% | 90.4% | 95.7% | 90.2% | 89.7% |
| 75% | 95.7% | 90.4% | 95.7% | 90.2% | 91.6% |
| 100% | 95.7% | 90.4% | 95.7% | 90.2% | 93.6% |
<!-- ceiling end -->

An oracle that knows every arm's first answer gets 95.7% at 25% on those answers and 90.4% when its choices are scored on second answers, where the best mix gets 87.2%. So about 3 points over the mix is what a perfect per-task router holds on fresh answers at 25%, and 0.7 points at 50%. From 75% on it holds less than the mix. With the probe paid on every task the ceiling is 0.2 points lower.

<!-- asked twice start -->
| Family | The two answers | Tasks | Share | First right | Second right | `haiku-high` right | `sonnet-low` right | `sonnet-med` right | `opus-xhigh` right |
|---|---|---|---|---|---|---|---|---|---|
| LiveCodeBench | differ | 10 | 5.0% | 40.0% | 60.0% | 90.0% | 100.0% | 90.0% | 90.0% |
| LiveCodeBench | say the same | 190 | 95.0% | 90.5% | 90.0% | 90.5% | 93.2% | 92.1% | 93.7% |
| MMLU-Pro | differ | 38 | 7.6% | 50.0% | 21.1% | 39.5% | 68.4% | 65.8% | 84.2% |
| MMLU-Pro | say the same | 462 | 92.4% | 87.9% | 87.9% | 87.9% | 89.8% | 89.2% | 94.8% |
<!-- asked twice end -->

The probe's two answers differ on 38 of 500 multiple-choice tasks and on 10 of 200 coding tasks. When they differ in multiple choice, the first answer is right on half of the tasks and `opus-xhigh` on 84%. When they agree, the probe is right on 88%. So disagreement is a signal. It is a table and no policy, because a second call has its price and only 700 tasks have one.

### Escalation on the wide menu

<!-- policies wide start -->
| Policy | 10% | 25% | 50% | 75% | 100% |
|---|---|---|---|---|---|
| **Escalation router (logistic regression, primary)** | +0.4 [0.1, 0.7] | +0.4 [0.0, 0.7] | +0.1 [-0.1, 0.4] | +0.1 [-0.2, 0.5] | +0.2 [-0.1, 0.5] |
| Gradient boosting | +0.2 (-0.3 to +0.6) | -0.1 (-0.7 to +0.4) | -0.3 (-0.8 to +0.2) | -0.2 (-0.7 to +0.4) | -0.2 (-0.8 to +0.4) |
| Category and thinking level | +0.2 (-0.1 to +0.5) | -0.1 (-0.5 to +0.3) | -0.4 (-0.7 to 0.0) | -0.1 (-0.4 to +0.2) | 0.0 (-0.4 to +0.2) |
| Two probes | -0.6 (-1.0 to -0.1) | +0.4 (-0.1 to +0.7) | +0.2 (0.0 to +0.5) | +0.2 (-0.1 to +0.5) | +0.2 (-0.1 to +0.5) |
| Control: category router, probe paid | -0.2 (-0.4 to +0.1) | -0.3 (-0.5 to -0.2) | -0.2 (-0.3 to -0.1) | 0.0 (-0.1 to 0.0) | 0.0 (0.0 to 0.0) |
| Control: signals shuffled | -0.2 (-0.5 to +0.1) | -0.4 (-0.7 to -0.1) | -0.2 (-0.6 to +0.1) | +0.2 (-0.2 to +0.6) | +0.3 (0.0 to +0.8) |
| Control: escalation at random | -0.8 (-1.3 to -0.4) | -1.6 (-1.9 to -1.2) | -1.2 (-1.7 to -0.7) | -0.5 (-1.2 to 0.0) | -0.5 (-1.3 to +0.1) |
<!-- policies wide end -->

<!-- levels wide start -->
| Workload | Budget | Escalation router | Category router | Best mix | Minus the category router, points | Minus the best mix, points |
|---|---|---|---|---|---|---|
| Pooled | 10% | 88.0% | 87.5% | 86.8% | +0.4 [0.1, 0.7] | +1.2 [0.8, 1.6] |
| Pooled | 25% | 90.6% | 90.2% | 88.6% | +0.4 [0.0, 0.7] | +2.0 [1.4, 2.5] |
| Pooled | 50% | 92.7% | 92.6% | 91.3% | +0.1 [-0.1, 0.4] | +1.4 [0.9, 1.8] |
| Pooled | 75% | 93.3% | 93.2% | 93.5% | +0.1 [-0.2, 0.5] | -0.1 [-0.5, 0.2] |
| Pooled | 100% | 93.4% | 93.2% | 94.0% | +0.2 [-0.1, 0.5] | -0.6 [-0.9, -0.3] |
| MMLU-Pro | 10% | 87.5% | 87.1% | 86.5% | +0.4 [0.1, 0.7] | +1.0 [0.6, 1.4] |
| MMLU-Pro | 25% | 89.9% | 89.4% | 88.5% | +0.5 [0.1, 0.9] | +1.4 [0.8, 2.0] |
| MMLU-Pro | 50% | 92.2% | 92.1% | 91.5% | +0.1 [-0.2, 0.4] | +0.7 [0.3, 1.2] |
| MMLU-Pro | 75% | 93.1% | 93.0% | 93.4% | +0.1 [-0.2, 0.4] | -0.3 [-0.6, 0.0] |
| MMLU-Pro | 100% | 93.3% | 93.1% | 93.8% | +0.2 [-0.1, 0.5] | -0.6 [-0.9, -0.3] |
| LiveCodeBench | 10% | 92.6% | 91.0% | 91.5% | +1.6 [0.6, 2.4] | +1.1 [0.0, 2.2] |
| LiveCodeBench | 25% | 94.3% | 92.6% | 92.8% | +1.7 [0.6, 2.6] | +1.5 [0.7, 2.3] |
| LiveCodeBench | 50% | 95.0% | 94.1% | 94.3% | +0.9 [0.2, 1.6] | +0.7 [0.0, 1.5] |
| LiveCodeBench | 75% | 95.2% | 95.0% | 95.0% | +0.2 [-0.5, 0.9] | +0.2 [-0.4, 0.8] |
| LiveCodeBench | 100% | 95.2% | 95.1% | 95.7% | +0.1 [-0.6, 0.9] | -0.5 [-1.2, 0.2] |
<!-- levels wide end -->

<!-- fixed price wide start -->
| Workload | Budget asked for | Escalation router | Category router, probe paid | Category router, asked directly |
|---|---|---|---|---|
| Pooled | 10% | 87.8% at 9.6% | 87.0% at 9.0% | 87.2% at 8.8% |
| Pooled | 25% | 90.5% at 24.5% | 89.3% at 22.1% | 89.8% at 22.9% |
| Pooled | 50% | 92.6% at 49.3% | 92.1% at 46.9% | 92.4% at 46.7% |
| Pooled | 75% | 93.3% at 74.3% | 93.1% at 70.9% | 93.2% at 70.9% |
| Pooled | 100% | 93.4% at 81.0% | 93.2% at 79.0% | 93.2% at 75.0% |
| MMLU-Pro | 10% | 87.3% at 9.6% | 86.6% at 8.8% | 86.7% at 8.5% |
| MMLU-Pro | 25% | 89.7% at 24.3% | 88.6% at 22.3% | 88.9% at 22.2% |
| MMLU-Pro | 50% | 92.0% at 49.1% | 91.6% at 46.9% | 91.8% at 47.4% |
| MMLU-Pro | 75% | 93.0% at 74.0% | 92.8% at 70.2% | 93.0% at 70.5% |
| MMLU-Pro | 100% | 93.2% at 85.1% | 93.1% at 78.5% | 93.1% at 75.0% |
| LiveCodeBench | 10% | 92.5% at 10.2% | 90.4% at 7.7% | 90.7% at 7.2% |
| LiveCodeBench | 25% | 93.9% at 24.4% | 90.7% at 12.8% | 91.8% at 17.6% |
| LiveCodeBench | 50% | 94.8% at 47.9% | 92.5% at 30.3% | 93.0% at 32.6% |
| LiveCodeBench | 75% | 95.1% at 64.5% | 94.4% at 62.1% | 94.8% at 65.9% |
| LiveCodeBench | 100% | 95.1% at 68.0% | 95.1% at 80.9% | 95.1% at 75.0% |
<!-- fixed price wide end -->

<!-- guarantee wide start -->
| Family | Tasks the threshold is chosen on | Splits that keep something | Share of held-out tasks kept | Wrong among the kept | Largest in one split | Splits at or below 5% |
|---|---|---|---|---|---|---|
| LiveCodeBench | 145 | 3 of 60 | 4.1% | 3.78% | 4.28% | 60 of 60 |
| MMLU-Pro | 600 | 1 of 60 | 0.3% | 4.86% | 4.86% | 60 of 60 |
<!-- guarantee wide end -->

`live/escalation_wide`: the same policies, the same probe, and the same splits, with seven arms to escalate to. The category router it is compared with is the one of part A on `wide`, and a test checks that both files hold the same value for it.

- **The gain is the same as with five arms: 0.36 points [0.02, 0.74] at 25%.** The escalation router gets 90.6% right, the category router 90.2%, and the best mix 88.6%. At 50% it is 0.12 points [-0.14, 0.42], so again nothing measurable.
- **Against the best mix it is 1.97 points [1.39, 2.54] at 25%.** Most of that is the category router's own gain on seven arms.
- **In coding it gains 1.68 points [0.60, 2.64] at 25%, and in MMLU-Pro 0.48 points [0.11, 0.89].**
- **The controls lose here too.** The probe paid for and not used: -0.31 points. Signals shuffled: -0.43. Escalation at random: -1.58.
- **The secondary predictors are in the same order as with five arms.** Two probes +0.41, gradient boosting -0.09, category and thinking level -0.10. They have no interval, and none of them is named as a result.
- **At one fixed price** the escalation router gets 90.5% right at 24.5% of Opus's cost, and the category router that is asked directly 89.8% at 22.9%.
- **The guarantee table is the same as on five arms.** It depends only on the probe's answers, and the probe is the same.
- **On second answers** the gain is +0.9 points at 25%, with a middle 90% of the splits from -0.3 to +1.9, on the 700 tasks that have one.

More arms to escalate to did not make the signal more useful. What decides is how well the probe's answer tells right from wrong, and that did not change.

### MLflow

`make mlflow` writes one run per menu, predictor, and share of fitted tasks into the local folder `mlruns/` and serves MLflow's page. Each run holds its parameters, its metrics, the results file, and the figure. The folder is git-ignored. The committed export is `results/live/escalation_runs.csv`. MLflow holds no number that is not in a results file, and a test compares the two.

## The public tests as a signal

<!-- public tests start -->
| Arm | Run | Answers | Were run | Passed every public test | Hit the time limit | Share of public tests passed, mean |
|---|---|---|---|---|---|---|
| `haiku-high` | b0 | 88 | 83 | 80 | 0 | 91.7% |
| `haiku-high` | b1 | 242 | 237 | 226 | 0 | 93.7% |
| `haiku-high` | c1 | 725 | 691 | 676 | 0 | 93.6% |
| `haiku-high` | c2 | 200 | 195 | 183 | 0 | 91.9% |
| `haiku-med` | b1 | 242 | 239 | 221 | 0 | 91.8% |
| `haiku-med` | c1 | 725 | 703 | 683 | 1 | 94.6% |
| `haiku-med` | c2 | 200 | 197 | 185 | 0 | 93.2% |
| `haiku-med` | p1 | 88 | 85 | 82 | 0 | 93.2% |
<!-- public tests end -->

The example tests ran in the locked grading container, with the frozen grader and the same 6 seconds, one container at a time. 2,334 evaluation answers of the two probes, 2,262 ran, and 1 hit the time limit. The 72 that did not run were cut off, refused, or held no code, or belong to the one task that shows no example test. The hidden tests were not decoded for this.

## Checks

<!-- checks start -->
| Number | Value |
|---|---|
| Made-up data, signals are noise: escalation minus category router at 25%, points | -0.3 |
| Made-up data, signals are noise: escalation minus category router at 50%, points | -0.2 |
| The same: datasets whose interval claims a gain at 25% | 0% |
| The same: datasets whose interval claims a gain at 50% | 0% |
| Made-up data, signals carry something: the gain at 25%, points | +0.5 |
| Made-up data, signals carry something: the gain at 50%, points | +1.0 |
| The same: datasets whose interval finds it at 25% | 85% |
| The same: datasets whose interval finds it at 50% | 100% |
| A gain that can be worked out, at 25% and 50%: worked out and found, points | 10.1 and 10.0, 17.4 and 17.4 |
| Random escalation: largest distance from the line | 1e-16 |
| Saving when the router is the mix, largest over the budgets | 3e-15 |
| Part B's rows against Gate 2B's stored ones, largest difference | 0 |
| Resamples behind each interval | 1,000 |
| Part C, `claude5`: the category router against Gate 2B's stored one, largest difference | 0 |
| Part C, `claude5`: two ways to score a split, largest difference | 0 |
| Part C, `wide`: two ways to score a split, largest difference | 0 |
| Part A: two ways to score a split, largest difference | 3e-14 |
| Evaluation tasks left out because an arm has no answer | 0 |
| Prices, models, and accounting are as the docs say | yes |
<!-- checks end -->

The code of part C was run on made-up data before it read a real row (`live/escalation_check`). Where the probe's signals are noise, the escalation router lost 0.3 and 0.2 points against the category router, and its interval claimed a gain in none of 20 datasets. Where they carry something, it found the gain in 85% and 100% of the datasets. A gain that can be worked out by hand came out to 0.1 points.

Part A has checks of its own.

- **The five arms come out as in Gate 2B.** Part A scores the menu `claude5` again, on the table that now holds seven arms. All 156 values that Gate 2B stored for it, with their intervals, are equal to the last digit. A test checks the headline cells.
- **Two ways to score a split agree** to 3e-14.
- **Every request of a new arm is the main run's request with another arm.** The built prompts were checked against their stored fingerprints before they were sent. All 12,028 requests were answered at the first attempt, and each task has exactly one answer per arm and sample.
- **No row of Gate 2B changed.** `git diff` on `results/live/eval_scores.csv` shows added lines only.
- **No coding answer of a new arm was stopped by the time limit** (`live/time_limit_again_2c`), with Chrome open. The grader, its image, and the 6 seconds are unchanged.
- **The best mix never gets worse with more arms**, in any of the 15 cells. It cannot, and a test checks that the code agrees.
- **No thinking block is stored.** The harness drops them when it saves a batch's answers, and the count of thinking tokens stays in the usage fields.

## Deviations from the prompt

1. **Parts B and C on the five arms ran before the paid part.** The prompt has them as step 5, after the main run. They need no new answer, and the plan was committed before either read an evaluation row (`df95481`). The public tests ran first, as the prompt asks.
2. **The Console limit is $100 and not $110.** Your decision. December stood at $49.72, so the workspace had $50.28 of room for this gate's cap of $50.
3. **Chrome stayed open while coding answers were graded.** Your decision. The owner setup asks to close it. Grading ran one container at a time, with the same 6 seconds, and nothing else of mine ran beside it. The batch runner did wait for the next block's batches meanwhile, which is light. The time limit stopped none of the 2,512 coding answers of the new arms, so the second-try rule had nothing to do (`live/time_limit_again_2c`).
4. **No answer of pilot `p3` was reused.** The prompt allows it where the request was the same in every field. Its MMLU-Pro requests had the bank's prompt, and its coding answers were bought again so that every answer of an arm comes from one run. The plan says so.
5. **Two changes to the plan after its commit.** Both are listed at the end of the plan. The coding task `abc350_c` shows no public test, so its answers are not run and get the zeros of an answer that was not run. A refused answer reports no count of thinking tokens, so its two thinking signals are 0. Each was found when the code first met the real rows and stopped with an error, before any outcome or score was read (`2a75f33`, `741b9b6`).
6. **The number of part C is the envelope score.** The prompt says that the price is set on the fitted side to meet the budget. The plan scores the escalation router as Gate 2B scores the category router, and reports the fixed price beside it. See "One price set on the fitted side". This reading is mine.
7. **Names and files.** The three single requests per arm run as `dsmoke`. This gate's checks and money tables have files of their own (`api_check_2c`, `time_limit_again_2c`, `effort_spend.csv`, `effort_plans.csv`), so those of Gate 2B stay as they were. Its answers are appended to `eval_scores.csv`, as the prompt asks, and git shows only added lines there.
8. **Two tests of Gate 2B changed.** They took every row of `eval_scores.csv` for a row of Gate 2B. They now leave out this gate's runs, and a new test checks this gate's rows and money the same way.
9. **MLflow needs a switch for a local file store.** Version 3.18.2 refuses one unless `MLFLOW_ALLOW_FILE_STORE=true` is set. `make mlflow` and the script set it. Nothing leaves the machine.
10. **Blocks 2 to 4 and the second sample are one commit.** The next block was out while the last one was graded, and the tables are only exported when nothing is in flight.
11. **Added after results were known,** as checks and descriptions only: the choice to leave `haiku-high` out of one panel of the "why" figure, the exact cases of the binomial bound in a unit test, and the list of refused questions below.
12. **One fix to part A's code after its first run.** The mean of thinking tokens in the seven-arm table is now taken over the answers that report a count. Before, two refused answers per arm made it empty for MMLU-Pro and for the pooled row. I ran part A again. The 14 empty means are filled, and no other value changed beyond the sixteenth digit. A test pins it. The quality, cost, and every comparison were not touched.

## Problems hit

1. **Block 3 of the main run stopped twice, with a batch still out.** The runner sized a part of a chunk by the chunk's mean worst case. The part's own first requests were a little longer, so the ledger refused it, and the error ended the run before the batch that was out had been collected. Nothing went over the cap: the ledger refused the request, as it should. The fix prices a part by its own requests before it is sent (`b169217`), with a test that fails on the old code. The cap rule is unchanged. The same command then finished the block.
2. **Block 4 stopped once for disk space.** 1.8 GB was free and the guard needs 3. It collected what was out and stopped. Another session's tests and the swap file move the free space between 1 and 9 GB on this machine. I deleted nothing. The space came back within minutes, and the same command went on.
3. **My session was interrupted twice by its usage limit during the paid runs.** The batches were out at Anthropic and the ledger had every one. The same command collected them. No request was sent twice: each task has one answer per arm and sample.
4. **Two tests of Gate 2B failed after the calibration run.** See deviation 8.
5. **A wrapper of mine reported "exit 0" for a run that had stopped.** It printed the exit code of `echo`. I read the last line of the run's own log from then on. No result depends on it.
6. **The seven-arm table first showed "not measured" for the mean of thinking tokens.** Two refused answers per arm report no count, and the mean was taken over all answers. It is now taken over the answers that report one, as in Gate 2B. See deviation 12.
7. **The labels of the two new arms sat beside each other's markers** in the frontier figure, once it was drawn with real data. Fixed, and looked at again.
8. **From parts B and C**, before the paid part: the coding task `abc350_c` shows no public test, a refused answer has no count of thinking tokens (both are the plan changes of deviation 5), and my first draft of the walkthrough said something wrong about the binomial bound. It is corrected, and the exact cases are in a unit test.

## Tests

`make test`: 570 passed, none skipped, and ruff is clean. The tests of this gate:

- **The code**: the effort analysis, the saving, the escalation policies, the binomial bound, and the public tests, on small made-up tables (`tests/test_live_effort.py`, `test_live_escalation.py`, `test_live_public_tests.py`).
- **The runner**: a part of a chunk is priced by its own requests, with the case that stopped block 3 (`tests/test_live_runner.py`).
- **The results**, in `tests/test_live_results.py`: this gate asked what Gate 2B asked with another arm, each task once per arm and sample, and kept to its cap. Batches cost half. The money rule was applied twice and held. No answer was stopped by the time limit. Part A rebuilds from the committed tables and gives Gate 2B's headline for the five arms. Part B is Gate 2B's gain in other units. Part C scores the category router as Gate 2B and part A do, on both menus. The export of the MLflow runs holds no number of its own.
- **The pages**: the numbers page and the tables of both reports are current, and every figure has its CSV.

## Open questions for you

1. **Which menu do the later gates serve?** This gate does not change `claude5` or its headline. With seven arms the category router gets 90.2% right at 25% where it gets 89.4% with five. Whether the service of the later gates routes over five or seven arms is your decision.
2. **Should `opus-xhigh` stay the reference?** Budgets are shares of its cost, and that is kept here so that every number lines up with Gate 2B. The data says its last 0.6 points cost 41% more than `opus-med`.
3. **`opus-high` was not bought.** The step from `medium` to `xhigh` is where the money goes, and `high` lies inside it. One more arm on the same tasks would cost about what one of the new arms cost, $13 to $16 for the first answers.
4. **Asking the probe twice.** Among the secondary predictors, the one with two probes has the highest mean on both menus (+0.45 and +0.41 points at 25%). It has no interval and it was not the planned primary, so it is not a result. A fair test needs its own plan and a second `haiku-med` answer for every task. The first answers of `haiku-med` cost under a dollar.
5. **Second answers for every task.** Only 828 tasks have two answers per arm. With all of them the oracle could be scored honestly everywhere, and the noise of each arm would be known per category.
6. **The guarantee kept almost nothing.** "At most 5% wrong with 95% confidence" passed in 3 of 60 splits in coding and 1 of 60 in MMLU-Pro. A looser target or more tasks to choose the threshold on would keep more. I did not try one, because the plan fixed the target.
7. **"Within one point" is not shown for `opus-med`, by a hair** (lower end -1.004). No more MMLU-Pro tasks are allowed, so this stays open with this data.
8. **The envelope score or one fixed price** as the number of part C. See deviation 6. Both are in the report. Which one a reader should quote is a point for the review.

## Run it yourself

```bash
make test
```

```bash
make gate-2c
```

```bash
make mlflow
```

The first runs ruff and every test. The second rebuilds this gate's results, figures, and numbers page from the small tables in git, sends nothing, and takes about 45 minutes. The third writes the runs of part C into `mlruns/` and serves MLflow's page on `http://127.0.0.1:5000`.
