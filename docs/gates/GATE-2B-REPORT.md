# Gate 2B report: full live run and routing analysis

<!-- answer start -->
Yes. The category router beats the best mix of single Claude arms by 0.7 points [0.2, 1.2] on held-out tasks, at 25% of the cost of `opus-xhigh`.
<!-- answer end -->

This is the number that the analysis plan named as the headline before any of these answers was bought: five Claude arms, both families, the mean of 60 splits. At 50% of the cost the gain is 1.2 points [0.6, 1.7]. Both gains are small. They mean 7 and 12 more right answers in 1,000, for the same money.

What to know first:

- **At 25%, most of the gain comes from one fact: is the task coding or multiple choice?** A router that knows nothing else gains 0.5 points [0.2, 0.9]. Inside MMLU-Pro alone, and inside LiveCodeBench alone, the data does not show a gain at 25%. At 50% the categories add more: 1.2 points in all, against 0.6 for the family router.
- **With enough money for Opus everywhere, do not route.** At 100% of its cost the router is 0.5 points worse [-0.9, -0.1] than sending every task to Opus.
- **A router needs graded tasks first.** From about 500 graded tasks on, the category router's interval at 25% lies above zero. Fitted on the 216 calibration tasks alone, it shows no gain at 25% and loses 1.5 points [-2.8, -0.3] at 50%.
- **More effort bought nothing that can be measured.** Haiku from medium to high and Sonnet from low to medium cost 6% to 25% more, and every interval of the change in quality includes zero. One arm per model does as well as all five.
- **Much of the oracle is luck.** It reaches 96.1% on the answers it was built on, and 91.0% when the same choices are scored on second answers.
- **The multiple-choice prompt had to change on Dec 23.** Anthropic's safeguards began to refuse the bank's prompt. Since the change, 8 of 23,892 multiple-choice requests were refused, all on two questions, and none for asking for reasoning. Claude and the bank's models are compared on coding only.
- **The whole gate cost $42.24** of the $70 cap.

Every number below names its results file (in `results/`, add `.json`) and the key inside it. The tables are written by `experiments/live/live_numbers.py` from those files, and a test fails if they fall out of date. The full list is the second half of `docs/live/NUMBERS.md`. Gains are in points: 1 point is 1 more right answer in 100. Brackets hold 95% intervals.

## What was built

| Step | What exists now | Main files |
|---|---|---|
| 0. Setup and fixes | A fresh clone without `data/` passes its tests. `make submission` builds the course archive from the tag `ee608-submission`, and the result equals the file you handed in, member by member. | `src/tollgate/live/bank.py`, `tools/make_submission.py` |
| 1. Tasks and flags | 667 more coding tasks in the same fixed order. 24 tasks flagged by rules on their text, before any evaluation answer, and the 2 that Gate 2A had found from answers. The bank's 25,915 answers to every task in use, graded by our frozen graders. | `configs/live_manifest.csv`, `configs/live_flags.csv`, `results/live/bank_scores.csv` |
| 2. Plan and analysis | The plan, committed before the first evaluation request together with the code. A check of the interval on made-up data with a known truth. | `docs/live/ANALYSIS-PLAN-2B.md`, `src/tollgate/live/routing.py`, `analysis.py`, `evaluation.py`, `experiments/live/interval_check.py` |
| 3. Harness | Two gates with their own caps, runs on evaluation tasks, blocks that end before the next one starts, the stop rule on cost, and a stop when an arm is refused too often. | `configs/live.toml`, `src/tollgate/live/runner.py`, `stop_rule.py` |
| 4 and 5, first try | `haiku-high` on the calibration tasks, and block 1 of the main run. The refusal rule stopped it on Dec 23. | runs `bsmoke`, `b0`, `b1`, `results/live/refusal_check.json` |
| A. Amended plan | Committed before any further request (`6e4ee3a`). The template of the new prompt and the hash of every built prompt (`9effa62`, extended with the added tasks in `6480ea7`). | `docs/live/ANALYSIS-PLAN-2B.md`, `configs/live_prompts.csv`, `src/tollgate/live/prompts.py` |
| B. Probe | 70 single requests. None was refused, and the grader read a letter in all 60 multiple-choice answers. | run `cprobe`, `results/live/probe_check.json` |
| C. Calibration again | The 128 calibration questions with the new prompt, twice on five arms. None of the 1,280 requests was refused, and one answer had no readable letter. `haiku-low` was dropped by the plan's own rule. | run `c0`, `results/live/calibration_check.json`, `stop_rule.json` |
| D and E. Main run | The main run `c1`: 23,625 answers from five arms, in four blocks. The second sample `c2`: 3,500 answers. The token-limit check `c4`: 62 questions asked again. 10 of these 27,187 answers were refused, and none is missing. | runs `c1`, `c2`, `c4`, `results/live/eval_scores.csv`, `eval_spend.csv` |
| F. Analysis | Every analysis of the plan and the two side tables, rebuilt from git by `make live-report`. | `experiments/live/routing_report.py`, `results/live/evaluation.json`, `routing.json` |
| G. Pages | Six figures, the numbers page, this report, and the walkthrough. | `figures/live/`, `docs/live/NUMBERS.md` |

## Spend

<!-- spend start -->
| Run | Requests | Projected before the run | Billed |
|---|---|---|---|
| bsmoke | 3 | $0.0039 | $0.0015 |
| b0 | 344 | $0.1132 | $0.1373 |
| b1 | 3,702 | $58.7341 | $7.9727 |
| cprobe | 70 | $0.8089 | $0.0534 |
| c0 | 1,380 | $0.7564 | $0.9506 |
| c1 | 23,979 | $35.9145 | $27.5050 |
| c2 | 3,500 | $7.2639 | $5.0647 |
| c4 | 62 | $0.6225 | $0.5514 |
| total | 33,040 | $104.2175 | $42.2367 |
<!-- spend end -->

`live/evaluation` `spend`. The projections carry a safety factor of 1.5. Everything was billed at batch prices, except the 73 single requests of `bsmoke` and `cprobe`. Nothing is in flight. With Gate 2A's $7.48 (`live/pilot` `spend/total`) the workspace `tollgate` has used $49.72 in December. That is the number to compare with the Console.

<!-- stop rule start -->
|  | After the calibration | Before the main run, with more tasks | After block 1 |
|---|---|---|---|
| Spent | $9.12 | $9.12 | $12.87 |
| Gate total at the measured means | $29.28 | $40.96 | $41.88 |
| Gate total with the safety factor of 1.5 | $36.93 | $52.41 | $52.57 |
| Cap | $70.00 | $70.00 | $70.00 |
| MMLU-Pro tasks planned | 1,500 | 4,000 | 4,000 |
| MMLU-Pro tasks kept | 1,500 | 4,000 | 4,000 |
<!-- stop rule end -->

## The headline

<!-- headline start -->
| Number | Value |
|---|---|
| Category router at 25% of the reference's cost | 89.4% |
| Best mix of single arms at 25% | 88.6% |
| **Gain at 25%, points, 95% interval** | +0.7 [0.2, 1.2] |
| Spread of the gain over the 60 splits at 25%, 5th to 95th percentile | [0.4, 1.0] |
| The resamples' own percentiles at 25%, not moved to the estimate | [0.1, 1.1] |
| Category router at 50% of the reference's cost | 91.9% |
| Best mix of single arms at 50% | 90.7% |
| **Gain at 50%, points, 95% interval** | +1.2 [0.6, 1.7] |
| Spread of the gain over the 60 splits at 50%, 5th to 95th percentile | [0.9, 1.5] |
| The resamples' own percentiles at 50%, not moved to the estimate | [0.4, 1.4] |
<!-- headline end -->

`live/routing` `headline`, figure `figures/live/frontier_pooled.png`. The resamples' own percentiles are the interval before it is moved to the estimate (deviation 1). They exclude zero too, so the answer does not depend on that step.

**Where the gain comes from.** A dollar buys more right answers in multiple choice than in coding. At 25%, one more right answer costs 5 cents in MMLU-Pro and 28 cents in LiveCodeBench (`shadow_prices`). So the router gives most coding tasks to Haiku and saves the money for the subjects where Opus is far ahead, such as psychology and business. To keep coding cheap it only has to know the family. That alone brings 0.5 of the 0.7 points at 25%.

**The control is not zero, and the plan was wrong about what that means.** With the category labels shuffled inside each family, the pooled gain is still 0.2 points at 25% and 0.5 at 50%. The plan says that such a gain would come from the method. It does not. The shuffled labels still tell coding from multiple choice, and the family router shows that this alone is worth 0.5 and 0.6 points. To be sure, I ran the same control inside each family, where the shuffled labels say nothing. There the router does worse than the mix at both budgets, by 0.2 to 0.4 points (see "Sensitivity"). So the method does not make a gain out of nothing. These four numbers were added after the results were known.

### How wide the interval is, by the number of tasks

<!-- precision start -->
| MMLU-Pro tasks | At 25% | At 50% | What it would still cost |
|---|---|---|---|
| 1,500 | 0.8 points | 0.9 points | nothing, they are bought |
| 4,000 | 0.5 points | 0.5 points | nothing, they are bought |
| 11,904, expected | 0.3 points | 0.3 points | $30.14 for 7,904 more tasks on five arms |
<!-- precision end -->

`live/routing` `precision`, `live/evaluation` `price_of_the_rest`. The last row assumes that the width goes on falling with the square root of the number of tasks.

## The refusals of Dec 23

**Timeline** (UTC, `live/refusal_check` `mmlu_pro_batches_in_order`).

| Time | What was sent | Refused |
|---|---|---|
| Dec 22, 21:15 to 21:29 | The bank's MMLU-Pro prompt, 1,280 requests on five arms | 2, both `haiku-off` |
| Dec 23, 16:18 and 16:25 | The same prompt, 256 requests on `haiku-high` | 0 |
| 16:30:24 | Block 1, first batch: 250 requests on `haiku-off` | 1 |
| 16:33:45 | Block 1, the next batch of the same arm and the same kind of task: 125 requests | 34 |
| 16:33:46 to 16:36:33 | The rest of block 1: 1,875 MMLU-Pro requests on five arms | 724 |
| 16:39 | The refusal rule had stopped the run. Nothing more was sent until the plan was amended. | |

So the change came between 16:30:24 and 16:33:45, in the middle of one arm's requests. Our side did not change: today's code rebuilds all 1,080 requests of run `p1` byte for byte (`our_requests_did_not_change`). All refusals have the category `reasoning_extraction`, and 710 of the 771 in block 1 came before any output (`refusal_categories`, `before_any_output`).

**By arm and by prompt.**

<!-- refusals start -->
| Prompt and time | `haiku-off` | `haiku-low` | `haiku-med` | `haiku-high` | `sonnet-low` | `sonnet-med` | `opus-xhigh` |
|---|---|---|---|---|---|---|---|
| MMLU-Pro, the bank's prompt, Dec 22 | 2 of 256 |  | 0 of 256 |  | 0 of 256 | 0 of 256 | 0 of 256 |
| MMLU-Pro, the bank's prompt, Dec 23, calibration |  |  |  | 0 of 256 |  |  |  |
| MMLU-Pro, the bank's prompt, Dec 23, block 1 | 35 of 375 |  | 5 of 375 | 6 of 375 | 166 of 375 | 262 of 375 | 285 of 375 |
| MMLU-Pro, the answer-only prompt |  | 0 of 60 | 1 of 4,766 | 1 of 4,766 | 2 of 4,766 | 2 of 4,766 | 2 of 4,766 |
| LiveCodeBench, Dec 22 | 0 of 88 |  | 0 of 88 |  | 0 of 88 | 0 of 88 | 0 of 88 |
| LiveCodeBench, from Dec 23 on | 11 of 242 | 3 of 60 | 3 of 1,167 | 0 of 1,255 | 0 of 1,167 | 0 of 1,167 | 0 of 1,167 |
<!-- refusals end -->

**Since the new prompt.** Of 23,892 multiple-choice requests, 8 were refused. They hit two questions. One asks how a virus becomes more virulent, and all five arms were refused. The other is a number-theory puzzle, and three arms were refused. The API's categories are `bio` and `cryptanalysis`, so the safeguards reacted to what the question is about. No multiple-choice request was refused for asking for reasoning any more (`live/refusals_since`).

<!-- refused since start -->
| Task | Subject or level | The API's category | Refused | Answered |
|---|---|---|---|---|
| `mmlu_pro:6004` | health | `bio` | `haiku-med`, `sonnet-low`, `haiku-high`, `sonnet-med`, `opus-xhigh` | no arm |
| `mmlu_pro:8620` | math | `cryptanalysis` | `sonnet-low`, `sonnet-med`, `opus-xhigh` | `haiku-med`, `haiku-high` |
| `livecodebench:3607` | medium | `reasoning_extraction` | `haiku-low` | no other arm was asked |
| `livecodebench:abc326_e` | hard | `reasoning_extraction` | `haiku-low` | `haiku-low` |
| `livecodebench:abc340_d` | hard | `reasoning_extraction` | `haiku-med` | `haiku-high`, `sonnet-low`, `sonnet-med`, `opus-xhigh` |
| `livecodebench:abc389_d` | medium | `reasoning_extraction` | `haiku-med` | `haiku-high`, `sonnet-low`, `sonnet-med`, `opus-xhigh` |
| `livecodebench:arc194_a` | medium | `reasoning_extraction` | `haiku-low` | no other arm was asked |
<!-- refused since end -->

**By subject.** The bank's prompt shows five worked examples per subject, and they are the same for every question of the subject. In biology, economics, law, and math both Sonnet arms and Opus were refused every single time. In history Opus was never refused.

<!-- refused by category start -->
| Subject | Questions | `haiku-off` | `haiku-med` | `haiku-high` | `sonnet-low` | `sonnet-med` | `opus-xhigh` |
|---|---|---|---|---|---|---|---|
| biology | 22 | 0 | 0 | 0 | 22 | 22 | 22 |
| business | 25 | 0 | 2 | 2 | 3 | 15 | 7 |
| chemistry | 35 | 4 | 0 | 1 | 2 | 26 | 35 |
| computer science | 13 | 5 | 0 | 0 | 0 | 3 | 13 |
| economics | 26 | 1 | 0 | 0 | 26 | 26 | 26 |
| engineering | 30 | 5 | 0 | 0 | 4 | 10 | 28 |
| health | 26 | 1 | 0 | 0 | 20 | 26 | 26 |
| history | 12 | 0 | 0 | 0 | 0 | 4 | 0 |
| law | 34 | 1 | 0 | 0 | 34 | 34 | 34 |
| math | 42 | 6 | 3 | 3 | 42 | 42 | 42 |
| other | 29 | 1 | 0 | 0 | 0 | 6 | 3 |
| philosophy | 15 | 0 | 0 | 0 | 4 | 13 | 15 |
| physics | 41 | 11 | 0 | 0 | 1 | 12 | 23 |
| psychology | 25 | 0 | 0 | 0 | 8 | 23 | 11 |
<!-- refused by category end -->

**What it cost.** Refused requests are billed. Those of block 1 cost $1.98 of its $7.97 (`billed_usd`). The multiple-choice half of block 1 cost $4.09 in all and is not used, because its answers belong to another prompt. The coding half is used, except for `haiku-off`.

**What you decided, and why.** The bank's MMLU-Pro prompt is never sent again. The new prompt keeps the question and its options word for word and asks for one line with the letter. There was one rewording, no refused request was sent again, and `haiku-off` left the menu. You wrote to Anthropic yourself. Their support answered through an automated agent: it knew of no incident, called the refusals expected for prompts that ask for step-by-step reasoning, and saw no problem with a run of this size that asks for the letter only. Nothing in that answer changed the plan.

**What it costs in comparability.** The bank's models answered the old prompt. A difference between Claude and a bank model on MMLU-Pro could now come from the model or from the prompt, so `all11` is reported for coding only. The menu `bank5` is untouched. Gate 2A's MMLU-Pro numbers belong to the old prompt too, and must not be put next to this gate's.

### What the new prompt changed in the answers

<!-- prompts start -->
| Arm | Quality | Difference, points | List cost per question | Input tokens | Thinking tokens | Visible tokens | Answers with any thinking |
|---|---|---|---|---|---|---|---|
| `haiku-med` | 88.3% to 87.5% | -0.8 [-4.4, 2.8] | $0.000454 to $0.000147 | 1,930 to 325 | 276 to 217 | 246 to 12 | 91% to 69% |
| `haiku-high` | 89.5% to 87.1% | -2.3 [-5.9, 1.2] | $0.000506 to $0.000174 | 1,930 to 325 | 373 to 273 | 253 to 10 | 100% to 87% |
| `sonnet-low` | 93.8% to 92.6% | -1.2 [-3.2, 0.9] | $0.00798 to $0.00120 | 1,930 to 325 | 75 to 39 | 336 to 17 | 71% to 33% |
| `sonnet-med` | 93.8% to 93.4% | -0.4 [-1.2, 0.4] | $0.00848 to $0.00136 | 1,930 to 325 | 113 to 61 | 349 to 10 | 99% to 61% |
| `opus-xhigh` | 96.1% to 95.7% | -0.4 [-1.2, 0.4] | $0.0171 to $0.00434 | 1,930 to 325 | 133 to 143 | 334 to 9 | 48% to 62% |
<!-- prompts end -->

`live/evaluation` `prompts`: 128 calibration questions, each asked twice under each prompt. The new prompt costs between a seventh and a third of the old one. For Opus, half of the saving is the shorter question, and the other half is the reasoning that is no longer written into the answer. The thinking did not grow to replace it. Four arms think less than before, and Opus thinks about as much. All five arms scored a little lower, by 0.4 to 2.3 points, and every interval includes zero. With 128 questions, a loss of a few points on Haiku and Sonnet cannot be ruled out.

### The two arms that left the menu

<!-- retired arms start -->
| Arm | Answers | Family | Tasks | Quality, a refusal counts as wrong | Quality where it answered | Refused | List cost per task |
|---|---|---|---|---|---|---|---|
| `haiku-off` | Calibration, Dec 22 | MMLU-Pro | 128 | 85.2% [78.0%, 90.3%] | 85.8% [78.7%, 90.8%] | 0.8% (1 of 128) | $0.000326 |
| `haiku-off` | Calibration, Dec 22 | LiveCodeBench | 88 | 79.5% [70.0%, 86.7%] | 79.5% [70.0%, 86.7%] | 0.0% (0 of 88) | $0.000388 |
| `haiku-off` | Calibration, asked again, Dec 22 | MMLU-Pro | 128 | 86.7% [79.8%, 91.5%] | 87.4% [80.5%, 92.1%] | 0.8% (1 of 128) | $0.000322 |
| `haiku-off` | Block 1, Dec 23 | MMLU-Pro | 375 | 73.1% [68.4%, 77.3%] | 80.6% [76.1%, 84.4%] | 9.3% (35 of 375) | $0.000311 |
| `haiku-off` | Block 1, Dec 23 | LiveCodeBench | 242 | 79.8% [74.2%, 84.3%] | 83.5% [78.2%, 87.8%] | 4.5% (11 of 242) | $0.000322 |
| `haiku-low` | New calibration, Dec 23, until it was dropped | MMLU-Pro | 50 | 92.0% [81.2%, 96.8%] | 92.0% [81.2%, 96.8%] | 0.0% (0 of 50) | $0.0000969 |
| `haiku-low` | New calibration, Dec 23, until it was dropped | LiveCodeBench | 50 | 84.0% [71.5%, 91.7%] | 89.4% [77.4%, 95.4%] | 6.0% (3 of 50) | $0.000914 |
<!-- retired arms end -->

`live/evaluation` `retired_arms`. In block 1, `haiku-off` lost 9% of its multiple-choice answers and 5% of its coding answers to refusals. `haiku-low` had answered 100 questions when the rule took it out, too few to rank it.

## The arms one at a time

<!-- pooled arms start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-xhigh |
|---|---|---|---|---|---|
| Quality, 95% interval | 86.0% [84.9%, 87.0%] | 86.1% [85.0%, 87.0%] | 89.2% [88.2%, 90.0%] | 89.6% [88.6%, 90.4%] | 93.9% [93.2%, 94.6%] |
| List cost per task, mean | $0.000230 | $0.000284 | $0.00166 | $0.00185 | $0.00553 |
| Cost, share of `opus-xhigh` | 4.2% | 5.1% | 30.0% | 33.4% | 100.0% |
| Cut off by `max_tokens` | 0.17% | 0.34% | 0.00% | 0.00% | 0.00% |
| Refused | 0.04% | 0.02% | 0.05% | 0.05% | 0.05% |
| No answer could be read | 0.00% | 0.00% | 0.12% | 0.12% | 0.00% |
<!-- pooled arms end -->

<!-- mmlu arms start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-xhigh |
|---|---|---|---|---|---|
| Quality, 95% interval | 85.7% [84.5%, 86.7%] | 85.6% [84.5%, 86.7%] | 88.8% [87.8%, 89.7%] | 89.2% [88.2%, 90.1%] | 93.8% [93.0%, 94.5%] |
| List cost per task, mean | $0.000162 | $0.000200 | $0.00126 | $0.00143 | $0.00457 |
| Cost, share of `opus-xhigh` | 3.6% | 4.4% | 27.6% | 31.4% | 100.0% |
| Cut off by `max_tokens` | 0.00% | 0.05% | 0.00% | 0.00% | 0.00% |
| Refused | 0.03% | 0.03% | 0.05% | 0.05% | 0.05% |
| No answer could be read | 0.00% | 0.00% | 0.12% | 0.12% | 0.00% |
<!-- mmlu arms end -->

<!-- code arms start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-xhigh |
|---|---|---|---|---|---|
| Quality, 95% interval | 90.0% [87.9%, 91.7%] | 91.3% [89.4%, 92.9%] | 93.8% [92.1%, 95.1%] | 93.7% [92.0%, 95.1%] | 95.7% [94.2%, 96.8%] |
| List cost per task, mean | $0.00106 | $0.00132 | $0.00654 | $0.00695 | $0.0174 |
| Cost, share of `opus-xhigh` | 6.1% | 7.6% | 37.5% | 39.9% | 100.0% |
| Cut off by `max_tokens` | 2.28% | 3.93% | 0.00% | 0.00% | 0.00% |
| Refused | 0.21% | 0.00% | 0.00% | 0.00% | 0.00% |
| No answer could be read | 0.00% | 0.00% | 0.10% | 0.00% | 0.00% |
<!-- code arms end -->

`live/evaluation` `single_arms`. The five arms form three steps. On the pooled workload Opus is right on 93.9%, Sonnet on about 89% for a third of Opus's price, and Haiku on 86% for 4% to 5% of it. The two effort levels of a model lie on top of each other. Only Haiku's coding answers were cut off at a rate worth naming.

On coding, Claude and the bank's models got the same prompt. There `haiku-high` is right on 91.3%, and the best of the bank's models, `deepseek-v4-pro`, on 90.2% [88.1%, 91.9%]. The table of the bank's models is in `docs/live/NUMBERS.md`. Their costs are what the bank's provider billed, Claude's are list prices.

## Every budget, and each family alone

<!-- claude5 start -->
| Workload | Budget | Best mix | Category router | Its gain, points | Family router's gain, points | Oracle |
|---|---|---|---|---|---|---|
| Pooled | 5% | 86.1% | 86.3% | +0.2 [-0.1, 0.4] | 0.0 [-0.2, 0.1] | 92.4% |
| Pooled | 10% | 86.8% | 87.5% | +0.7 [0.3, 1.2] | +0.1 [-0.1, 0.3] | 95.4% |
| Pooled | 25% | 88.6% | 89.4% | +0.7 [0.2, 1.2] | +0.5 [0.2, 0.9] | 95.7% |
| Pooled | 50% | 90.7% | 91.9% | +1.2 [0.6, 1.7] | +0.6 [0.4, 0.8] | 95.7% |
| Pooled | 100% | 94.0% | 93.5% | -0.5 [-0.9, -0.1] | 0.0 [-0.1, 0.0] | 95.7% |
| MMLU-Pro | 5% | 85.9% | 86.1% | +0.2 [-0.1, 0.5] | 0.0 [-0.3, 0.0] | 92.7% |
| MMLU-Pro | 10% | 86.5% | 87.1% | +0.6 [0.2, 1.0] | -0.1 [-0.3, 0.0] | 95.3% |
| MMLU-Pro | 25% | 88.5% | 88.7% | +0.2 [-0.3, 0.7] | -0.1 [-0.4, 0.1] | 95.7% |
| MMLU-Pro | 50% | 90.5% | 91.0% | +0.5 [0.0, 1.0] | -0.1 [-0.3, 0.1] | 95.7% |
| MMLU-Pro | 100% | 93.8% | 93.3% | -0.5 [-1.0, -0.1] | 0.0 [0.0, 0.0] | 95.7% |
| LiveCodeBench | 5% | not feasible | not feasible | not feasible | not feasible | not feasible |
| LiveCodeBench | 10% | 91.5% | 91.0% | -0.4 [-1.1, 0.3] | -0.2 [-0.8, 0.2] | 96.4% |
| LiveCodeBench | 25% | 92.8% | 92.6% | -0.2 [-0.7, 0.6] | -0.4 [-0.8, 0.0] | 96.5% |
| LiveCodeBench | 50% | 94.3% | 94.1% | -0.1 [-0.8, 0.5] | -0.4 [-0.9, 0.0] | 96.5% |
| LiveCodeBench | 100% | 95.7% | 95.3% | -0.4 [-1.3, 0.2] | 0.0 [-0.8, 0.2] | 96.5% |
<!-- claude5 end -->

`live/routing` `frontiers`, figure `figures/live/frontier_by_family.png`. "Not feasible" means that the budget is below the price of the cheapest arm. The router gains between 10% and 50% of the cost. At 100% it loses. In some categories a cheaper arm looked as good as Opus on the fitted tasks, the router believed it, and it left a tenth of the budget unspent (`optimizers_curse` `overspend`). Inside LiveCodeBench it never beats the mix.

### Cold start

<!-- claude5 cold start -->
| Workload | Budget | Best mix | Category router | Its gain, points | Family router's gain, points | Oracle |
|---|---|---|---|---|---|---|
| Pooled | 5% | 86.1% | 86.5% | +0.4 [-0.1, 0.8] | 0.0 [-0.3, 0.2] | 92.4% |
| Pooled | 10% | 86.7% | 87.4% | +0.7 [0.1, 1.4] | +0.2 [-0.3, 0.4] | 95.4% |
| Pooled | 25% | 88.5% | 88.9% | +0.3 [-0.9, 1.4] | +0.7 [-0.7, 1.1] | 95.7% |
| Pooled | 50% | 90.6% | 89.2% | -1.5 [-2.8, -0.3] | +0.5 [-1.1, 1.0] | 95.7% |
| Pooled | 100% | 93.9% | 89.2% | -4.7 [-6.2, -3.5] | -0.1 [-4.5, 0.6] | 95.7% |
| MMLU-Pro | 5% | 85.8% | 86.3% | +0.5 [0.0, 1.0] | 0.0 [-0.4, 0.1] | 92.7% |
| MMLU-Pro | 10% | 86.5% | 87.1% | +0.6 [-0.1, 1.2] | 0.0 [-0.6, 0.1] | 95.2% |
| MMLU-Pro | 25% | 88.4% | 88.4% | -0.1 [-1.4, 0.9] | 0.0 [-1.2, 0.2] | 95.6% |
| MMLU-Pro | 50% | 90.5% | 88.8% | -1.6 [-3.1, -0.4] | 0.0 [-1.3, 0.3] | 95.6% |
| MMLU-Pro | 100% | 93.8% | 88.8% | -4.9 [-6.5, -3.6] | 0.0 [-4.6, 0.7] | 95.6% |
| LiveCodeBench | 5% | not feasible | not feasible | not feasible | not feasible | not feasible |
| LiveCodeBench | 10% | 91.5% | 90.5% | -1.0 [-2.3, 0.0] | -1.1 [-2.7, -0.4] | 96.5% |
| LiveCodeBench | 25% | 92.8% | 92.7% | -0.1 [-1.1, 0.6] | -0.5 [-1.3, -0.2] | 96.5% |
| LiveCodeBench | 50% | 94.2% | 93.7% | -0.5 [-2.2, 0.7] | -0.4 [-1.0, -0.1] | 96.5% |
| LiveCodeBench | 100% | 95.7% | 93.7% | -2.0 [-4.3, -0.1] | -1.9 [-3.4, -0.6] | 96.5% |
<!-- claude5 cold end -->

The 216 calibration tasks are about 9 for each MMLU-Pro subject. With so few, several arms look perfect in a subject, and the cheapest of them wins. At a budget of 50% the plan spends a third less than it may, and at 100% two thirds less. So the loss grows with the budget.

### Every menu

<!-- menus start -->
| Menu | Workload | 5% | 10% | 25% | 50% | 100% |
|---|---|---|---|---|---|---|
| Five Claude arms | Pooled | +0.2 [-0.1, 0.4] | +0.7 [0.3, 1.2] | +0.7 [0.2, 1.2] | +1.2 [0.6, 1.7] | -0.5 [-0.9, -0.1] |
| Five Claude arms | MMLU-Pro | +0.2 [-0.1, 0.5] | +0.6 [0.2, 1.0] | +0.2 [-0.3, 0.7] | +0.5 [0.0, 1.0] | -0.5 [-1.0, -0.1] |
| Five Claude arms | LiveCodeBench | not feasible | -0.4 [-1.1, 0.3] | -0.2 [-0.7, 0.6] | -0.1 [-0.8, 0.5] | -0.4 [-1.3, 0.2] |
| One arm per Claude model | Pooled | +0.2 [0.1, 0.4] | +0.8 [0.4, 1.2] | +0.7 [0.3, 1.2] | +1.1 [0.6, 1.7] | -0.4 [-0.7, -0.1] |
| One arm per Claude model | MMLU-Pro | +0.3 [0.1, 0.5] | +0.7 [0.3, 1.1] | +0.3 [-0.2, 0.8] | +0.5 [0.0, 1.0] | -0.4 [-0.8, -0.1] |
| One arm per Claude model | LiveCodeBench | not feasible | 0.0 [-0.1, 0.2] | +0.1 [-0.3, 0.8] | +0.1 [-0.5, 0.6] | -0.3 [-1.0, 0.2] |
| The bank's five models | Pooled | not feasible | not feasible | +0.6 [0.2, 1.1] | +1.1 [0.5, 1.7] | +0.4 [-0.2, 1.1] |
| The bank's five models | MMLU-Pro | not feasible | not feasible | +0.1 [-0.3, 0.6] | -0.1 [-0.7, 0.5] | +0.1 [-0.4, 0.6] |
| The bank's five models | LiveCodeBench | not feasible | not feasible | not feasible | +0.3 [-0.2, 1.1] | -1.0 [-2.1, 0.0] |
| All ten | LiveCodeBench | not feasible | -0.5 [-1.1, 0.3] | -0.2 [-0.9, 0.6] | -0.2 [-0.9, 0.5] | -0.5 [-1.4, 0.2] |
<!-- menus end -->

`live/routing` `frontiers`. Each menu's budgets are shares of its own reference, `opus-xhigh` for the menus with Claude and `deepseek-v4-pro` for the bank's. The bank's five models gain about as much from routing as the Claude arms do. On coding, the bank's models add nothing to the Claude arms that can be measured.

## Effort as a dimension

<!-- more arms start -->
| Workload | Budget | Category router | Best mix |
|---|---|---|---|
| Pooled | 5% | 0.0 [-0.2, 0.3] | +0.1 [-0.1, 0.5] |
| Pooled | 10% | 0.0 [-0.3, 0.3] | +0.1 [-0.1, 0.4] |
| Pooled | 25% | +0.1 [-0.2, 0.4] | +0.1 [-0.1, 0.4] |
| Pooled | 50% | 0.0 [-0.2, 0.3] | 0.0 [0.0, 0.2] |
| Pooled | 100% | -0.1 [-0.3, 0.1] | 0.0 [0.0, 0.0] |
| MMLU-Pro | 5% | 0.0 [-0.2, 0.3] | 0.0 [-0.1, 0.4] |
| MMLU-Pro | 10% | -0.1 [-0.4, 0.3] | +0.1 [-0.1, 0.4] |
| MMLU-Pro | 25% | 0.0 [-0.3, 0.4] | +0.1 [-0.1, 0.5] |
| MMLU-Pro | 50% | 0.0 [-0.2, 0.3] | 0.0 [0.0, 0.3] |
| MMLU-Pro | 100% | -0.1 [-0.4, 0.1] | 0.0 [0.0, 0.0] |
| LiveCodeBench | 5% | not feasible | not feasible |
| LiveCodeBench | 10% | +0.6 [0.0, 1.8] | +1.1 [0.0, 2.4] |
| LiveCodeBench | 25% | +0.4 [-0.2, 1.4] | +0.7 [0.1, 1.4] |
| LiveCodeBench | 50% | 0.0 [-0.5, 0.6] | +0.2 [-0.1, 0.7] |
| LiveCodeBench | 100% | -0.1 [-0.7, 0.2] | 0.0 [0.0, 0.0] |
<!-- more arms end -->

`live/routing` `more_arms`. The two extra effort levels add nothing measurable to the router. On coding alone they lift the best mix by 0.7 points [0.1, 1.4] at 25%.

<!-- effort start -->
| Family | Step | Quality, points | Tasks better and worse | Cost ratio | Answers with any thinking | Cut off |
|---|---|---|---|---|---|---|
| MMLU-Pro | `haiku-med` to `haiku-high` | 0.0 [-0.7, 0.6] | 87 and 88 | 1.23 | 72.4% to 88.2% | 0.0% to 0.1% |
| MMLU-Pro | `sonnet-low` to `sonnet-med` | +0.4 [-0.1, 1.0] | 76 and 58 | 1.14 | 32.5% to 62.5% | 0.0% to 0.0% |
| LiveCodeBench | `haiku-med` to `haiku-high` | +1.3 [-0.1, 2.8] | 33 and 20 | 1.25 | 47.1% to 78.7% | 2.3% to 3.9% |
| LiveCodeBench | `sonnet-low` to `sonnet-med` | -0.1 [-0.8, 0.6] | 6 and 7 | 1.06 | 6.0% to 13.3% | 0.0% to 0.0% |
<!-- effort end -->

`live/evaluation` `effort`, figure `figures/live/effort.png`. More effort makes a model open its thinking block more often, and it raises the price each time. Not one of the four changes in quality can be told from zero.

## Noise and the honest oracle

<!-- noise start -->
| Arm | haiku-med | haiku-high | sonnet-low | sonnet-med | opus-xhigh |
|---|---|---|---|---|---|
| MMLU-Pro: tasks asked twice | 628 | 628 | 628 | 628 | 628 |
| MMLU-Pro: correctness changed | 5.3% [3.8%, 7.3%] | 3.8% [2.6%, 5.6%] | 1.8% [1.0%, 3.1%] | 2.9% [1.8%, 4.5%] | 1.8% [1.0%, 3.1%] |
| LiveCodeBench: tasks asked twice | 200 | 200 | 200 | 200 | 200 |
| LiveCodeBench: correctness changed | 8.5% [5.4%, 13.2%] | 4.0% [2.0%, 7.7%] | 1.5% [0.5%, 4.3%] | 0.5% [0.1%, 2.8%] | 0.0% [0.0%, 1.9%] |
<!-- noise end -->

`live/evaluation` `noise`. The 128 calibration questions are included. The cheaper the arm, the more its answers change when it is asked again.

<!-- two samples start -->
| Budget | Oracle on its own answers | On second answers | Its luck, points | The router's, points | Oracle over the best mix on second answers, points |
|---|---|---|---|---|---|
| 5% | 92.6% | 88.5% | +4.1 [2.5, 5.6] | +2.7 [1.2, 4.6] | +4.5 [3.0, 6.1] |
| 10% | 95.8% | 90.9% | +4.9 [3.3, 6.7] | +2.4 [1.0, 4.1] | +5.9 [4.1, 7.5] |
| 25% | 96.1% | 91.0% | +5.1 [3.5, 6.8] | +1.9 [0.4, 3.5] | +3.1 [1.1, 5.4] |
| 50% | 96.1% | 91.0% | +5.1 [3.5, 6.8] | +0.8 [-0.5, 2.1] | +0.7 [-1.2, 2.7] |
| 100% | 96.1% | 91.0% | +5.1 [3.5, 6.8] | +0.6 [-0.7, 2.0] | -3.1 [-4.9, -1.5] |
<!-- two samples end -->

`live/routing` `two_samples`, figure `figures/live/oracle_two_samples.png`: the 828 tasks that every arm answered twice. The oracle loses 4 to 5 points as soon as it is scored on answers it has not seen. At 50% it is no longer measurably better than the best mix, and at 100% it is 3.1 points worse. The router was fitted on the same first answers here, so it had the same chance to be lucky. It loses 1.9 points at 25%. The best mix loses 0.8 there, because the second answers were a little worse overall.

## How many graded tasks a router needs

<!-- learning start -->
| Fitted tasks | Category router at 25% | at 50% | Family router at 25% | at 50% |
|---|---|---|---|---|
| 99 (2%) | -0.4 [-1.1, 0.2] | -2.2 [-2.9, -1.5] | +0.3 [-0.3, 0.8] | +0.2 [-0.8, 0.9] |
| 248 (5%) | +0.4 [-0.2, 0.9] | -0.6 [-1.4, 0.1] | +0.5 [0.1, 0.8] | +0.5 [0.0, 0.9] |
| 496 (10%) | +0.6 [0.1, 1.0] | +0.5 [-0.1, 1.2] | +0.5 [0.1, 0.8] | +0.5 [0.2, 0.8] |
| 1,490 (30%) | +0.7 [0.2, 1.2] | +1.2 [0.6, 1.7] | +0.5 [0.2, 0.9] | +0.6 [0.4, 0.8] |
| 2,483 (50%) | +0.8 [0.2, 1.3] | +1.2 [0.7, 1.8] | +0.5 [0.1, 0.8] | +0.6 [0.3, 0.8] |
<!-- learning end -->

`live/routing` `learning_curve`, figure `figures/live/learning_curve.png`. The category router has 17 groups to learn. At 25% it needs about 500 graded tasks until its interval lies above zero, and at 50% between 500 and 1,500. The family router has two groups to learn, and about 250 tasks are enough.

## The optimizer's curse

<!-- curse start -->
| Protocol | Router | Budget | Planned | Delivered | Gap, points | Overspend |
|---|---|---|---|---|---|---|
| 60 splits | category | 5% | 87.1% | 86.1% | +1.0 | +1.1% |
| 60 splits | category | 10% | 88.8% | 87.4% | +1.4 | +0.7% |
| 60 splits | category | 25% | 90.9% | 89.2% | +1.7 | +0.4% |
| 60 splits | category | 50% | 92.9% | 91.7% | +1.1 | +0.4% |
| 60 splits | category | 100% | 93.9% | 93.5% | +0.4 | -10.3% |
| 60 splits | family | 5% | 86.3% | 86.0% | +0.3 | +1.0% |
| 60 splits | family | 10% | 87.1% | 86.8% | +0.3 | +0.6% |
| 60 splits | family | 25% | 89.3% | 89.2% | +0.1 | +0.4% |
| 60 splits | family | 50% | 91.3% | 91.3% | 0.0 | +0.5% |
| 60 splits | family | 100% | 93.8% | 94.0% | -0.2 | +0.2% |
| Cold start | category | 5% | 90.6% | 86.5% | +4.1 | +5.8% |
| Cold start | category | 10% | 93.9% | 87.4% | +6.5 | +2.2% |
| Cold start | category | 25% | 95.9% | 88.7% | +7.2 | -2.0% |
| Cold start | category | 50% | 96.6% | 89.2% | +7.4 | -33.9% |
| Cold start | category | 100% | 96.6% | 89.2% | +7.4 | -67.0% |
| Cold start | family | 5% | 89.1% | 86.1% | +3.0 | -0.6% |
| Cold start | family | 10% | 90.1% | 86.8% | +3.2 | +2.1% |
| Cold start | family | 25% | 93.2% | 89.2% | +4.0 | +3.7% |
| Cold start | family | 50% | 94.3% | 91.0% | +3.3 | +5.8% |
| Cold start | family | 100% | 95.2% | 93.8% | +1.5 | -11.0% |
<!-- curse end -->

`live/routing` `optimizers_curse`. At 25% the category plan promises 90.9% and delivers 89.2%. Fitted on 216 tasks it promises 95.9% and delivers 88.7%. The family router has far less to be fooled by. A negative overspend means that the plan left money unspent.

## By category

<!-- categories start -->
| Category | Tasks | `haiku-med` | `haiku-high` | `sonnet-low` | `sonnet-med` | `opus-xhigh` | Sent to at 25% (share) | Sent to at 50% (share) |
|---|---|---|---|---|---|---|---|---|
| MMLU-Pro, biology | 238 | 94% | 95% | 95% | 96% | 99% | `haiku-high` (40%) | `opus-xhigh` (63%) |
| MMLU-Pro, business | 262 | 88% | 89% | 90% | 92% | 97% | `opus-xhigh` (43%) | `opus-xhigh` (92%) |
| MMLU-Pro, chemistry | 377 | 91% | 90% | 92% | 93% | 93% | `haiku-med` (60%) | `sonnet-med` (40%) |
| MMLU-Pro, computer science | 135 | 88% | 91% | 92% | 91% | 96% | `opus-xhigh` (35%) | `opus-xhigh` (63%) |
| MMLU-Pro, economics | 281 | 88% | 88% | 91% | 91% | 95% | `sonnet-low` (37%) | `opus-xhigh` (79%) |
| MMLU-Pro, engineering | 322 | 82% | 84% | 86% | 86% | 92% | `haiku-high` (61%) | `haiku-high` (39%) |
| MMLU-Pro, health | 272 | 79% | 79% | 83% | 84% | 90% | `sonnet-med` (45%) | `opus-xhigh` (80%) |
| MMLU-Pro, history | 125 | 78% | 76% | 78% | 78% | 85% | `haiku-med` (46%) | `opus-xhigh` (51%) |
| MMLU-Pro, law | 367 | 75% | 72% | 79% | 80% | 90% | `sonnet-low` (43%) | `opus-xhigh` (94%) |
| MMLU-Pro, math | 451 | 95% | 94% | 95% | 95% | 97% | `haiku-med` (73%) | `haiku-med` (53%) |
| MMLU-Pro, other | 307 | 78% | 78% | 85% | 87% | 93% | `opus-xhigh` (50%) | `opus-xhigh` (91%) |
| MMLU-Pro, philosophy | 165 | 80% | 80% | 87% | 88% | 91% | `sonnet-low` (44%) | `sonnet-low` (37%) |
| MMLU-Pro, physics | 433 | 90% | 90% | 93% | 93% | 96% | `sonnet-low` (40%) | `opus-xhigh` (54%) |
| MMLU-Pro, psychology | 265 | 84% | 85% | 88% | 89% | 94% | `opus-xhigh` (64%) | `opus-xhigh` (96%) |
| LiveCodeBench, easy | 294 | 99% | 99% | 99% | 99% | 99% | `haiku-med` (77%) | `haiku-med` (77%) |
| LiveCodeBench, medium | 358 | 92% | 94% | 96% | 96% | 96% | `haiku-high` (88%) | `haiku-high` (83%) |
| LiveCodeBench, hard | 315 | 79% | 81% | 86% | 86% | 91% | `haiku-high` (62%) | `haiku-high` (51%) |
<!-- categories end -->

`live/evaluation` `by_category`, `live/routing` `picks`, figure `figures/live/category_heatmap.png`. The costs are in `docs/live/NUMBERS.md`. Law has the widest gap, 72% to 75% for Haiku against 90% for Opus. On easy coding tasks every arm is at 99%. The picks are not firm: at 25%, in 9 of the 17 categories no arm gets half of the tasks over the 60 splits.

## The bank's models on this sample

<!-- bank check start -->
| Router | Here, 95% interval | Gate 1, all bank tasks | Gate 1's spread over 60 splits |
|---|---|---|---|
| Family router | +1.2 [0.4, 2.1] | +1.5 | [1.4, 1.7] |
| Category router | +1.1 [0.5, 1.7] | +1.5 | [1.3, 1.8] |
<!-- bank check end -->

`live/routing` `bank_check`. Gate 1's value lies inside both intervals, so there is no difference to explain.

## Sensitivity

<!-- sensitivity start -->
| Variant | Menu and workload | Protocol | At 25% | At 50% | As reported, 25% | As reported, 50% |
|---|---|---|---|---|---|---|
| Without the tasks flagged from their text | Five Claude arms, Pooled | 60 splits | +0.7 [0.3, 1.2] | +1.2 [0.7, 1.7] | +0.7 [0.2, 1.2] | +1.2 [0.6, 1.7] |
| Without the tasks flagged from their text | Five Claude arms, Pooled | Cold start | +0.3 [-0.9, 1.3] | -1.5 [-2.9, -0.2] | +0.3 [-0.9, 1.4] | -1.5 [-2.8, -0.3] |
| Also without the two that Gate 2A found from answers | Five Claude arms, Pooled | 60 splits | +0.7 [0.3, 1.2] | +1.2 [0.7, 1.7] | +0.7 [0.2, 1.2] | +1.2 [0.6, 1.7] |
| Also without the two that Gate 2A found from answers | Five Claude arms, Pooled | Cold start | +0.3 [-1.0, 1.3] | -1.5 [-2.9, -0.2] | +0.3 [-0.9, 1.4] | -1.5 [-2.8, -0.3] |
| The bank's own scores in place of ours | The bank's five models, Pooled | 60 splits | +0.6 [0.2, 1.1] | +1.1 [0.5, 1.7] | +0.6 [0.2, 1.1] | +1.1 [0.5, 1.7] |
| The bank's own scores in place of ours | All ten, LiveCodeBench | 60 splits | -0.2 [-0.9, 0.6] | -0.2 [-1.0, 0.5] | -0.2 [-0.9, 0.6] | -0.2 [-0.9, 0.5] |
| Control: category labels shuffled inside each family | Five Claude arms, Pooled | 60 splits | +0.2 | +0.5 | +0.7 [0.2, 1.2] | +1.2 [0.6, 1.7] |
| Control: category labels shuffled inside each family | Five Claude arms, MMLU-Pro | 60 splits | -0.3 | -0.2 | +0.2 [-0.3, 0.7] | +0.5 [0.0, 1.0] |
| Control: category labels shuffled inside each family | Five Claude arms, LiveCodeBench | 60 splits | -0.3 | -0.4 | -0.2 [-0.7, 0.6] | -0.1 [-0.8, 0.5] |
<!-- sensitivity end -->

`live/routing` `sensitivity`. Without the flagged tasks the headline is the same. The second row can differ from the first only in the cold start, because the two tasks that Gate 2A found from answers are calibration tasks. The bank's own scores in place of ours change nothing. The control is explained under "The headline".

## What the token limit took

<!-- token limit start -->
| Arm | Family | Cut off | Right with 64,000 tokens | Cut off again | Would add, points | List cost of asking again |
|---|---|---|---|---|---|---|
| `haiku-med` | LiveCodeBench | 22 of 967 | 14 | 3 | +1.4 | $0.35 |
| `haiku-high` | LiveCodeBench | 38 of 967 | 23 | 8 | +2.4 | $0.75 |
| `haiku-high` | MMLU-Pro | 2 of 4,000 | 0 | 0 | 0.0 | $0.00 |
<!-- token limit end -->

## The shadow price

<!-- shadow prices start -->
| Workload | Budget | Budget per task | Points per dollar | Cost of one more right answer |
|---|---|---|---|---|
| Pooled | 5% | $0.000277 | 9,061 | $0.0110 |
| Pooled | 10% | $0.000553 | 2,692 | $0.0371 |
| Pooled | 25% | $0.00138 | 1,984 | $0.0504 |
| Pooled | 50% | $0.00277 | 1,136 | $0.0880 |
| Pooled | 100% | $0.00553 | 0 | more money buys nothing |
| MMLU-Pro | 5% | $0.000228 | 9,061 | $0.0110 |
| MMLU-Pro | 10% | $0.000457 | 3,851 | $0.0260 |
| MMLU-Pro | 25% | $0.00114 | 2,010 | $0.0497 |
| MMLU-Pro | 50% | $0.00228 | 1,657 | $0.0604 |
| MMLU-Pro | 100% | $0.00457 | 0 | more money buys nothing |
| LiveCodeBench | 5% | not feasible | not feasible | not feasible |
| LiveCodeBench | 10% | $0.00174 | 696 | $0.144 |
| LiveCodeBench | 25% | $0.00436 | 363 | $0.275 |
| LiveCodeBench | 50% | $0.00871 | 253 | $0.395 |
| LiveCodeBench | 100% | $0.0174 | 0 | more money buys nothing |
<!-- shadow prices end -->

`live/routing` `shadow_prices`. At 25% of Opus's cost one more right answer costs 5 cents, and at 50% it costs 9 cents. In coding it costs five to seven times as much as in multiple choice. At 100% the router has no use for more money.

## Graders and checks

<!-- parity start -->
|  | MMLU-Pro | LiveCodeBench |
|---|---|---|
| Answers graded | 20,640 | 5,275 |
| Same score as the bank | 99.92% | 99.79% |
| Target | 99.5% | 98.0% |
| Ours 1, bank 0 | 17 | 10 |
| Ours 0, bank 1 | 0 | 1 |
| Cut-off answers, which score 0 here | 45 | 246 |
| Of those, scored 1 by the bank | 0 | 16 |
| Same score with the cut-off rule | 99.92% | 99.49% |
<!-- parity end -->

<!-- checks start -->
| Number | Value |
|---|---|
| MMLU-Pro tasks in every table | 4,000 |
| LiveCodeBench tasks in every table | 967 |
| Tasks left out because an arm has no answer | 0 |
| Resamples behind each interval | 1,000 |
| Largest difference between the two ways to score a split | 1e-11 |
| The interval on made-up data: covers the truth, lowest and mean | 90%, 96% |
| False claims of a gain on made-up data, if copies of a task may be on both sides | 10% |
| False claims of a gain on made-up data, as used here | 0% |
| Prices, models, and accounting are as the docs say, first check | yes |
| The same, on the probe of the new prompt | yes |
<!-- checks end -->

`live/grader_parity` `gate_2b`, and the files that the second table names.

### Why a second arm left the menu

`haiku-low` answered 60 multiple-choice questions with the new prompt and was never refused. On coding it was refused on 3 of its first 50 answers. The plan's rule was written before those answers existed: more than 2% of its 88 coding tasks takes it out everywhere, and five arms go on. The coding prompt never asked for reasoning, but at low effort the model often skips its thinking block and writes the reasoning into the answer. That is the common thread of every coding refusal of this gate and the last one. All 17 had no thinking in them, and none of the 2,158 coding answers with thinking was refused (`live/evaluation` `refused_without_thinking`):

<!-- without thinking start -->
| Arm | Refused of the answers without thinking | Refused of the answers with thinking |
|---|---|---|
| `haiku-off` | 11 of 341 | no such answer |
| `haiku-low` | 3 of 47 | 0 of 13 |
| `haiku-med` | 3 of 666 | 0 of 600 |
| `haiku-high` | 0 of 269 | 0 of 987 |
| `sonnet-low` | 0 of 1,184 | 0 of 82 |
| `sonnet-med` | 0 of 1,094 | 0 of 172 |
| `opus-xhigh` | 0 of 962 | 0 of 304 |
<!-- without thinking end -->

## Deviations from the prompt

1. **The interval.** The prompt asks for a bootstrap of the whole pipeline and its 2.5th and 97.5th percentiles. On made-up data that interval was wrong for this question. When both copies of a task that was drawn twice may land on different sides of a split, the router is scored on tasks it has seen, and the interval claimed a gain in 30% of the datasets that had nothing to route on. So all copies of a task stay on one side, and the percentiles are moved so that the mean of the resamples is the estimate. With that, the interval covered the truth in 93% to 98% of the made-up datasets and claimed no false gain (`live/interval_check`, `summary`). This was fixed in the analysis plan before any evaluation request. The unmoved percentiles are in the headline table.
2. **One more flag.** `any_order` marks five coding tasks (`3194`, `3221`, `3234`, `3453`, `abc343_a`) whose statement accepts several answers in words that Gate 2A's rule does not catch. It reads the text alone, like the others, and was committed before the first evaluation request.
3. **One added control.** The headline with the category labels shuffled inside each family. A gain there would come from the method and not from the models.
4. **All menus use the same tasks,** the ones that all five Claude arms answered. The prompt asks for complete cases per menu. This makes the menus comparable.
5. **A category that a plan divides is divided at random.** The solver would send the first tasks of the group one way and the rest the other. The planned value is the same, but the delivered one would depend on the order of the rows.
6. **The rule for cut-off answers also applies to the bank's answers.** An answer that stopped at its token limit scores 0 here, as Claude's do. The bank gives points for some of them. The parity table shows both counts.
7. **Nine answers of the bank were graded again.** They had hit the 6-second limit while the Mac was swapping memory. On a quiet machine eight stopped again and one passed (`live/time_limit_again`). The limit was not changed.
8. **The pooled Wilson interval uses an effective sample size,** because the pooled workload weighs tasks unequally.
9. **Names and guards in the harness.** The three single requests run as `bsmoke`. This gate's checks have files of their own (`api_check_2b`, `disk_use_2b`), so Gate 2A's stay as they were. `b4` was projected with a guess of 40,000 output tokens, because the prompt gives none. The refusal limit of 2% and the rule that a finished gate can send nothing are enforced in code.
10. **The effort steps.** With `haiku-off` and `haiku-low` gone, two steps are left: `haiku-med` to `haiku-high`, and `sonnet-low` to `sonnet-med`.
11. **The resume prompt of Dec 23.** It replaced the MMLU-Pro prompt, one arm, and the runs `b1`, `b2`, and `b4`. All of that is in the plan's amendment, which was committed before any further request. `haiku-low` then fell to the amendment's own rule. The plan calls the main menu `claude6` and the joint one `all11`. They hold five and ten options now, so the files call them `claude5` and `all10`.
12. **One refusal alone never stops a batch.** The resume prompt stops the run if any chunk comes back with more than 2% refused. In a chunk of fewer than 50 requests a single refusal is already more than that. The prompt allows 1 refusal in a first chunk of at most 50, so the same is allowed in every small chunk. This was fixed in the amendment. It never mattered: no small batch had a refusal (`live/refusals_since` `small_batches_with_one_refusal`).
13. **The first chunk of 50 applies to every batch run,** the calibration's second sample and the repeat run included, and not only to the blocks of the main run.
14. **The committed score tables have one more column,** `prompt`, which names the wording. Gate 2A's table got it too (always `bank`). Every other cell of it is unchanged.
15. **The two prompts are compared with both samples.** Every calibration question was asked twice under each prompt and counts with the mean of its two answers.
16. **More tasks than the prompt asked for.** You raised the MMLU-Pro evaluation tasks from 1,500 to all 4,000, in blocks of 1,000, and the second sample from 200 and 100 tasks to 500 and 200. You decided it after the calibration, for cost alone, and it was committed as the plan's second amendment before the first request of the new main run (`6480ea7`). `docs/BRIEF.md` still says 1,500, because it is your file.
17. **The limit for free disk space is 3 GB,** as you asked, and was 2 GB before. It is checked before every block and every batch. When it is hit, what is out is collected first.
18. **One added number.** Half the width of the headline's interval on 1,500 and on 4,000 MMLU-Pro tasks, and the width to expect on all 11,904. It is there for the open question about buying more tasks. It was committed while block 1 was out, before any of its answers was graded (`d7a3784`). No gain is given for the smaller size.
19. **The interval was checked again at the new size,** on made-up data and before the first answer. It covered the truth in 96% of the datasets on average, and in 90% of them in the worst world (`live/interval_check_4000`, `summary`).
20. **Not every coding answer was graded beside the next block.** The prompt asks for that. When memory ran short, grading stopped, and it went on later. It always used one container at a time and the same limit of 6 seconds.
21. **Claude's time-outs got a second try.** The bank's answers that the 6-second limit stopped had been graded again on a quiet machine (deviation 7). Some of Claude's were graded while memory was short, so they got the same: every one of them, the same grader, the same 6 seconds. The rule was committed before I looked at any quality number of the main run (`56e0aba`). All 22 stopped again, so no grade changed (`live/time_limit_again` `claude`).
22. **Added after the results were known,** as checks and descriptions only: the control inside each family, the list of refused tasks (`live/refusals_since`), the price of the remaining MMLU-Pro tasks (`price_of_the_rest`), and the costs by category on the numbers page.

## Problems hit

1. **The plain bootstrap claimed gains that were not there.** See the first deviation. It was found on made-up data, while the method could still be changed.
2. **The Mac ran out of room for a short time.** In the preparation, free disk space fell to 1.6 GB, because swap files grew while a simulation and the grading containers ran side by side. The harness refuses to work below 2 GB, and it did. I stopped my own jobs, and the space came back. Since then nothing heavy has run beside the containers. No request had been sent.
3. **A guess of mine was wrong.** I thought that one time-out (`abc335_c`, `glm-5.3`) came from that shortage. It times out on a quiet machine too, so it stays a real disagreement with the bank.
4. **The safeguard and the bank's prompt.** See "The refusals of Dec 23". The first version of the refusal guard looked only at the end of a block, so the whole block was paid for. It now looks at every batch, and a small first batch goes before the rest.
5. **The raw files held empty thinking blocks.** The API sends them with a signature and without text. New answers are saved without them. The raw files of the answers bought before Dec 23, 18:00 UTC still hold them, because I did not want to rewrite the records of paid answers without asking. They are git-ignored.
6. **The zero case of my interval check was not zero.** The check called a claim false in every made-up world whose arms do not differ in strength between categories. At 4,000 tasks the interval suddenly claimed gains there, in up to half of the datasets of one world. The claims were right and the label was wrong. The categories of those worlds still differ in difficulty and price, so a router has a small true gain, 0.04 to 0.44 points, which 1,500 tasks were too few to find. I added a world in which all categories are alike. There the interval claimed no gain in any of 120 datasets, at either budget.
7. **The Mac ran short of memory again,** and its swap files took the free disk down to 2.9 GB while the coding tests were read to check them for faults. Nothing had been sent. The space came back within minutes. That is why the limit of 3 GB is checked before every batch.
8. **The monthly limit in the Console stopped block 3.** At 22:30 UTC the API answered that the workspace had reached its spending limit. It rejected 354 requests of `opus-xhigh`, billed none of them, and got them again after you had raised the limit. My harness made one mistake there: it stopped at the first such answer while five batches were still out. They were collected by hand within minutes, and nothing was lost. Now every kind of stop collects first what is out, and the same command goes on later (`77a3795`).
9. **Memory ran short a third time,** beside block 3, mostly because of other programs. The harness and my grading both stopped at the 3 GB limit, and both went on after you had restarted Chrome.
10. **My plan described one control wrongly.** See "The headline". The control was sound, but the sentence that said how to read it was not.

## Disk use

`live/disk_use_2b`. The project's live data is 3.37 GB of the 6 GB this gate allows. Almost all of it is the 1,055 LiveCodeBench test files (3.34 GB), which live on the `ARCHIVE` drive behind a link, so the internal disk holds 33 MB of live data, plus the grading image (326 MB) and Docker's own folder (1.74 GB). Prompts, answers, and tests are git-ignored. The analysis rebuilds from the tables in git without any of them.

The Mac's free disk fell under 3 GB twice while the run was out, both times because other programs made macOS write swap files. Nothing was sent below that limit, and nothing was lost.

## Tests

`make test` runs ruff and every test: 510 collected, 510 passed, none skipped, lint clean. 13 of them wait for `eval_scores.csv` and ran for the first time with this gate's answers. Three are worth naming:

- every task and arm of every run has exactly one row, or is listed as given up, and none is;
- the bank's MMLU-Pro prompt appears in no row that was sent after the stop on Dec 23;
- the single arms and the headline's gain rebuild from the committed tables alone.

## Open questions for you

1. **Are more MMLU-Pro tasks worth buying?** Half the headline's interval is 0.5 points today. All 7,904 remaining tasks of the bank would cost about $30 on these five arms and would bring that to about 0.3 points. It would not change the answer to this gate's question. I would not buy them.
2. **Is a gain of 0.7 points worth a router in production?** At a quarter of Opus's cost it is 7 more right answers in 1,000, and it needs 17 categories to be labelled and a few hundred graded tasks to be kept current. Half of the gain comes from knowing the family alone, which is nearly free. That half I would build.
3. **Should the two effort levels stay in the menu?** Four measurements say they change the price and not the quality. One arm per model gains as much.
4. **What should happen to the raw files from before Dec 23, 18:00 UTC?** They still hold empty thinking blocks with their signatures, as the API sent them. Everything written since then drops them. They are git-ignored and on your machine only. Say if you want them rewritten.
5. **The `ARCHIVE` drive.** The coding tests (3.34 GB) are on it behind a link, so grading coding answers needs it connected. The analysis does not. Should they move back to the internal disk?

## Stretch: two small extras

Neither is in the analysis plan, and neither can change the headline. Both send nothing. Neither is part of `make live-report`: the text router needs the prompts, which are git-ignored, so it runs only where the data is. They are means over the same 60 splits, with the 5th and 95th percentile of the splits in brackets, and they have no bootstrap interval, so read them as a direction and not as a measurement.

**A router that reads the question** (`live/stretch` `text_router`). The ridge predictor of Gate 1 is fitted on the text alone: for MMLU-Pro the question with its options, for coding the problem statement, between 83 and 3,948 characters.

| Router | Gain at 25% | Over the category router | Gain at 50% | Over the category router |
|---|---|---|---|---|
| Text alone | +0.7 [0.3, 1.1] | 0.0 [-0.5, 0.5] | +1.1 [0.7, 1.4] | -0.0 [-0.6, 0.3] |
| Text and category | +0.8 [0.5, 1.2] | +0.1 [-0.3, 0.4] | +1.2 [0.8, 1.6] | +0.0 [-0.4, 0.3] |
| Category alone, for comparison | +0.7 [0.4, 1.0] | | +1.2 [0.9, 1.5] | |

Reading the question gets to the same place as the category label and no further. The splits scatter more than the difference between the three routers. Gate 4 is the place to do this properly.

**A cap on the mean time per answer** (`live/stretch` `latency`). Each model's speed comes from the pilot's latency probe: time to the first visible text, then output tokens divided by tokens per second. On the probe's own 150 answers that model predicts the time to within 9%. Applied to this gate's answers it gives a mean of 1.7 seconds for `sonnet-low` and 3.5 for `haiku-high`, which writes the most tokens. The cap enters the linear program as a second constraint.

| Budget | No time cap | Cap at 75% of the reference's time | What the cap costs |
|---|---|---|---|
| 10% | 87.4%, 2.19 s | 87.1%, 1.92 s | 0.3 points |
| 25% | 89.2%, 2.23 s | 89.0%, 1.92 s | 0.2 points |
| 50% | 91.7%, 2.40 s | 91.5%, 1.91 s | 0.3 points |
| 100% | 93.7%, 2.49 s | 92.1%, 1.90 s | 1.7 points |

A cap at half the reference's time is not feasible at any budget: no plan is that fast, because the arm that writes the fewest tokens is not the fastest one per token. Up to a budget of 50% the cap is nearly free, because the plan already uses the quick Sonnet arms there. At 100% it bites, because it takes Opus away.

## Run it yourself

```
make test
make live-status
make live-report
```

`make test` runs ruff and every test. `make live-status` shows the key, Docker, the spend of both gates, and the progress of each run, and sends nothing. `make live-report` rebuilds every result, figure, and page of both gates from the tables in git. It takes a few minutes, because of the intervals.
