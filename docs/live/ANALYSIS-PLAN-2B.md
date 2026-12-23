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

## Amendment of Dec 23

Written after the refusal rule stopped the main run at the end of block 1, and committed before any further request. It was decided from refusal counts and costs alone (`results/live/refusal_check.json`), before any quality number of block 1 was seen. Where it differs from the text above, it wins.

**Why.** The bank's MMLU-Pro prompt shows five worked examples and asks the model to think step by step. On Dec 23 Anthropic's safeguards refused 759 of 2,250 such requests as attempts to collect a model's reasoning. This project needs only the final answer, so it stops asking for anything else.

**What changes**

1. **The MMLU-Pro prompt.** The question and its options stay word for word. The worked examples and the request to think step by step are gone, and the model is asked for one line with the letter. The template is `prompts.answer_only` in `configs/live.toml`, and `configs/live_prompts.csv` holds the hash of every built prompt. Both are committed before the first request. The bank's MMLU-Pro prompt is never sent again, and no answer to it enters a router, a mix, an oracle, or a table of the arms in the menu.
2. **The coding prompt stays.** It never asked for reasoning. Block 1's answers to 242 coding tasks stay in use for the five arms of the new menu that gave them.
3. **The arms.** `haiku-off` leaves every menu and is sent nothing more. `haiku-low` joins (`claude-haiku-5-5`, adaptive thinking, effort `low`). So `claude6` is `haiku-low`, `haiku-med`, `haiku-high`, `sonnet-low`, `sonnet-med`, `opus-xhigh`. `claude3` is unchanged. The effort steps of Haiku now start at `haiku-low`.
4. **The bank.** Its models answered the old prompt, so `all11` is reported for `livecodebench` only. `bank5` is unchanged, because it uses only the bank's own answers.
5. **The calibration.** The 128 MMLU-Pro calibration tasks are asked again with the new prompt, twice, on all six arms. `haiku-low` also answers the 88 coding calibration tasks. The cold start fits on these answers, and on the coding answers of `p1` and `b0`.

The question, the headline, the workloads, the budgets, the routers, the splits, the interval, and the way the answer follows from the interval do not change.

**Two rules for the calibration, fixed now**

- **Refusals.** If `haiku-low` is refused on more than 2% of its coding answers, it is dropped everywhere and the other five arms go on. If any other arm is refused on more than 2% in a family, the run stops and Shaurya decides.
- **Format.** If the grader finds no letter in more than 2% of an arm's complete answers, the run stops and Shaurya decides. The grader stays frozen.

Applied on Dec 23, 18:46 UTC: `haiku-low` was refused on 3 of its first 50 coding answers. That is more than 2% of its 88 tasks whatever the rest would say, so it is dropped everywhere, and the coding calibration that was meant for it is not finished. The menu that this plan calls `claude6` has five arms: `haiku-med`, `haiku-high`, `sonnet-low`, `sonnet-med`, `opus-xhigh`. The result files call it `claude5`, and `all11` is `all10`. This was written before the main run.

The stop rule on cost is applied after the calibration, when the new prompt has a price, and once more after the first block of the new main run.

**One rule for the main run.** In every block, each arm and family first sends at most 50 requests, and the rest only if at most 1 of them was refused. If a chunk comes back with more than 2% refused, what is out is collected and nothing more is sent. A single refusal does not count as more than 2%, however small the chunk is.

**Two side tables are added**

- The 128 calibration questions under both prompts, for the five arms that answered both: quality with a paired interval, list cost, and thinking tokens. Every arm answered every question twice under each prompt, so a question counts with the mean of its two answers. It shows what moving the reasoning out of the answer changed.
- `haiku-off`: what it scored and how often it was refused. It is in no menu.

**Names of the runs.** `b1` ended with block 1. `cprobe` is a probe of single requests, `c0` the new calibration, `c1` the new main run, `c2` the second sample in place of `b2`, and `c4` the token-limit check in place of `b4`.

## Second amendment of Dec 23: more tasks

Committed before the first request of the new main run. Shaurya decided it after the calibration, for cost alone, before any evaluation answer to the new prompt existed. Where it differs from the text above, it wins.

**Why.** With the new prompt a multiple-choice question costs between a seventh and a third of what it did. So all 4,000 evaluation tasks of the manifest now fit into a gate that was planned with 1,500. By the pilot's numbers, 4,000 tasks measure the gap between two arms to about 1.0 points, and 1,500 to about 1.7 (`results/live/plan.json`, `precision`). The whole gate is projected at $40.96 from the measured means, and at $52.41 with the safety factor (`results/live/stop_rule.json`).

**What changes**

1. **MMLU-Pro tasks.** Evaluation tasks 1 to 4,000 in place of 1 to 1,500, in four blocks of 1,000. All 4,000 have been in `configs/live_manifest.csv` since Gate 2A. The 967 coding tasks and their four blocks stay.
2. **Second sample.** The first 500 MMLU-Pro and the first 200 coding evaluation tasks, in place of 200 and 100.
3. **Weights.** The pooled workload still counts the families 11,904 to 967. The weight of one task follows from the new counts: 1.15 for an MMLU-Pro task and 0.39 for a coding task. With 1,500 tasks it was 1.52 and 0.19.
4. **Files.** `configs/live_prompts.csv` and `results/live/bank_scores.csv` gained the 2,500 added tasks. No older row changed. The rules for broken tasks, which read a task's text and nothing else, went over the added tasks and flagged none, so `configs/live_flags.csv` did not change.
5. **Cost.** If the whole gate projects above $60 with the safety factor, nothing is sent and Shaurya decides. The stop rule keeps its steps of 250 tasks and now starts from 4,000.
6. **Disk.** Nothing is sent while less than 3 GB are free. What is out is collected first, and the same command goes on later.

**What does not change.** The five arms, both prompts, the question, the headline, the budgets, the routers, the splits, the interval, the first chunk of 50, the rule of 2%, and the cap of $70.

**The interval, checked again.** The check on made-up data was repeated with 4,000 MMLU-Pro tasks, before the first answer of the run (`results/live/interval_check_4000.json`, `summary`). The interval covered the truth in 96% of the datasets, and in 90% of them in the worst world. The first check called every claim false in worlds whose arms do not differ in strength between categories. Such a world still holds a small gain, because its categories differ in difficulty and price, and with 4,000 tasks a router finds it. So a world was added in which all categories are alike. There the interval claimed no gain in any dataset.

**Added while block 1 was out, before any of its answers was graded.** Half the width of the headline's interval on the first 1,500 MMLU-Pro tasks and on all 4,000, and the width to expect on all 11,904 of the bank. It is there for one question: are more tasks worth buying? No gain is reported for the smaller size, because the headline is the one on all tasks.
