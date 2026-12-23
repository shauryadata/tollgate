# Analysis plan for Gate 2B

Committed before the first evaluation request, together with the code that carries it out (`src/tollgate/live/routing.py`, `evaluation.py`, `analysis.py`). A later change is listed in the gate report under "Deviations", with its reason.

## Question and headline

With current Claude arms, does a router beat the best mix of single arms on held-out tasks, and by how much?

**The headline** is the gain of the category router over the best mix at 25% of the cost of `opus-xhigh`: pooled workload, menu `claude6`, mean of 60 splits. The same at 50% comes second. The answer follows from the headline and its interval. If the interval includes zero, the data does not show a gain. No other number can take its place.

## Tasks, quality, and cost

- The first 1,500 MMLU-Pro and all 967 LiveCodeBench evaluation tasks of `configs/live_manifest.csv`. If the stop rule on cost lowers the first number, the plan stays the same.
- Claude: this repo's grade of the first answer (run `b1`) and its list cost. Bank models: this repo's grade of the bank's answer and the bank's recorded cost. The two costs are different kinds of number, and every `all11` result says so.
- One rule for both: an answer that was cut off or refused scores 0. A request that failed on every attempt is no answer.
- A task is used if all six Claude arms have an answer. The tasks left out are counted. All menus use the same tasks.

## Definitions

| Term | Meaning |
|---|---|
| Workloads | `mmlu_pro`, `livecodebench`, and `pooled`. Pooled weighs the families 11,904 to 967, as in the bank, by scaling each task's row of quality and cost. |
| Menus | `claude6`: the six arms. `claude3`: `haiku-med`, `sonnet-med`, `opus-xhigh`. `bank5`: the bank's models. `all11`: both. `claude6` is the primary one. |
| Reference | `opus-xhigh`. For `bank5`, `deepseek-v4-pro`. Budgets are 5%, 10%, 25%, 50%, and 100% of its mean cost. A budget below the cheapest plan is "not feasible". |
| Best mix | The upper envelope of the single arms on the scored tasks. |
| Routers | `GroupMean` by family, and by category (family with subset: 14 of MMLU-Pro, 3 of LiveCodeBench). |
| Oracle | The same optimizer on the true scores. A ceiling, not a policy. |
| 60 splits | `bank_split` with seeds 0 to 59: 30% of each family is fitted, 70% is scored. |
| Cold start | Fit on the 216 calibration tasks, score on every evaluation task. |

## Interval

1,000 resamples with seed 608. Each draws tasks with replacement inside each family, splits ten times, fits, solves, and scores. Two details were settled on made-up data with a known truth (`results/live/interval_check.json`, `summary`), before any evaluation answer existed:

1. **All copies of a task stay on one side of a split.** If they may fall on both sides, the router is scored on tasks it has seen, and the plain 95% interval claims a gain in 30% of the datasets that have nothing to route on.
2. **The 2.5th and 97.5th percentiles are moved so that the mean of the resamples is the estimate.** A resample holds fewer different tasks, so its routers are weaker and its gains lie too low. Moved, the interval covered the truth in 93% to 98% of the datasets and claimed no false gain. The unmoved percentiles are reported next to it.

The scatter over the 60 splits is also given, and is called a spread.

## What else is reported

1. Single arms: quality with a Wilson interval, cost, and rates of cut-off, refused, and unreadable answers.
2. Every workload, menu, protocol, router, and budget: quality, the best mix, the gain, and its interval.
3. Effort: `claude6` against `claude3` at equal budget. Inside a model, on the same tasks: the paired difference in quality, the cost ratio, how often the arm thinks, and how often it is cut off.
4. Noise between two answers. An oracle and a category router built on first answers, scored on first and on second ones.
5. The headline when 2%, 5%, 10%, 30%, and 50% of the tasks are fitted.
6. Planned against delivered quality at each budget, for both protocols.
7. Every arm in each of the 17 categories, and where the category router sends it at 25% and 50%.
8. The gain of `bank5` at 50%, next to Gate 1's. If they differ by more than the interval, the cause is looked for.
9. The headline without the flagged tasks (`configs/live_flags.csv`), and once more without the two that Gate 2A found from answers. `bank5` and `all11` with the bank's own scores.
10. What the token limit took from each arm (run `b4`, never part of the tables above).
11. The shadow price at each budget, and what one more right answer costs there.

One control is added: the headline with the category labels shuffled inside each family. A gain there would come from the method and not from the models.

## If the plan meets a surprise

- If more than 25% of the 88 coding calibration answers of `haiku-high` are cut off, it answers MMLU-Pro only. `claude6` then has five arms on coding and pooled.
- The size of the run can change for cost alone, never after looking at quality.
