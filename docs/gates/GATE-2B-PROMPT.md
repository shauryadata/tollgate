# Gate 2B: full live run and routing analysis

You are working for Shauryaditya Singh on the Tollgate project. Read `BRIEF.md` in this same folder in full before doing anything. It was updated on Dec 22, 2026, after Gate 2A. Its standing rules apply to this whole session.

Then read these in the repo at `~/projects/tollgate`: `docs/gates/GATE-2A-REPORT.md`, `docs/live/SCHEMA.md`, `configs/live.toml`, everything in `src/tollgate/live/`, `experiments/16_bank.py`, `experiments/15_bootstrap.py`, `experiments/17_optimizers_curse.py`, `src/tollgate/evaluate/frontier.py`, and `src/tollgate/predict/group_mean.py`. This gate reuses all of them.

## Goal

One question. With current Claude arms, measured first-hand, does a router beat the best mix of single arms on held-out tasks, and by how much?

Gate 1 found a gain of 7.7 points on 2023 models and 1.5 points on the 2026 response bank, whose five models are close in quality. The Gate 2A pilot shows Claude arms that are about 11 points apart in quality and about 50 times apart in cost. So there is room. This gate measures whether routing uses it.

The gate has two halves. First the full run on the bank's evaluation tasks. Then the routing analysis, with intervals. A result of "no gain" is a result. Report whatever the data says.

This gate spends real money. Its hard cap is **$70**, enforced by the ledger. It is separate from the $7.48 of Gate 2A. The expected bill is about $52. The gate creates no account and makes nothing public. Stop when it is finished. Do not start Gate 3.

## What the review of Gate 2A found

Gate 2A passed an independent review on a second machine (Linux, from the files in git).

- 361 tests pass and 3 skip without the data. Lint is clean.
- Every list cost and billed cost in `pilot_scores.csv`, recomputed from the token counts and `live.toml` prices, equals the table to 1e-18.
- The ledger holds 190 estimates and 190 charges, 22 batches, none open, $7.4801 in total, 2,548 requests. The largest value that "spent + worst case in flight + worst case next" ever reached was $29.83 against the $30 cap.
- No evaluation task was sent. Every quality, interval, and noise figure in the report was reproduced.

Three things to fix in Step 0:

1. **Fresh clone.** Two tests in `tests/test_live_bank.py` fail when the `data/` folder does not exist, because `bank.py` asks for the free space of a missing folder. A fresh clone must pass, with only the data tests skipped.
2. **`make submission`.** On `main` it now packs Gate 2 files. It must build the course archive from the tag `ee608-submission` and nothing else.
3. **One ruler.** The pilot's bank table uses the bank's own scores. From now on, bank answers are graded by this repo's frozen graders wherever they share an analysis with Claude arms (see the brief).

## Decisions for this gate

These are fixed unless Shaurya changes one when he starts the session. If he does, apply it and list it under "Deviations" in the report.

| Topic | Decision | Reason |
|---|---|---|
| Arms | Six: `haiku-off`, `haiku-med`, `haiku-high` (new), `sonnet-low`, `sonnet-med`, `opus-xhigh` | `haiku-high` gives a three-point effort curve on the cheapest model for about $2 |
| `opus-med` | Not in this gate | In the pilot it matched `opus-xhigh` on 60 tasks and cost only 9% to 16% less. It would add about $24 |
| MMLU-Pro tasks | The first 1,500 evaluation tasks in manifest order | Measures the gap between two arms to about 1.7 points. 2,000 would give 1.5 |
| LiveCodeBench tasks | All 967 evaluation tasks | 300 would measure a gap to about 4.0 points. 967 gives about 2.2, for about $13 more |
| Token limits | Unchanged: 8,000 for MMLU-Pro, 20,000 for LiveCodeBench | The calibration answers were made with them. A side check measures what the limit costs |
| Benchmark faults | Tasks stay in. A list of flagged tasks is fixed from the task text before any evaluation answer exists, and every headline is also given without them | Scores stay comparable with the bank, and no task is dropped after seeing a score |
| Latency | No new probe | The pilot's probe is enough until the service gate |
| Graders | Frozen. Multiple choice version 1, code version `28fef95-3` | Changing a grader now would break parity. If a change seems needed, stop and ask |
| Cap | $70 for this gate | Expected bill about $52 |

The task order was fixed in Gate 2A before any Claude answer existed, so any prefix is a fair sample. More MMLU-Pro tasks can be added in a later gate at the cost of the new tasks only.

## Numbers to plan with

Mean billed cost per task in the pilot's batch run (`results/live/pilot_scores.csv`, run `p1`):

| Arm | MMLU-Pro | LiveCodeBench |
|---|---|---|
| `haiku-off` | $0.000163 | $0.000194 |
| `haiku-med` | $0.000225 | $0.000642 |
| `sonnet-low` | $0.003973 | $0.003557 |
| `sonnet-med` | $0.004240 | $0.003817 |
| `opus-xhigh` | $0.008717 | $0.010140 |
| `haiku-high` (a guess: twice `haiku-med`) | $0.00045 | $0.0013 |

Expected bill from those means, with no safety factor:

| Run | What | Expected |
|---|---|---|
| `b0` | `haiku-high` on the calibration tasks | $0.2 |
| `b1` | Main run: 1,500 MMLU-Pro ($26.7) and 967 LiveCodeBench ($19.0), six arms | $45.6 |
| `b2` | Repeat run on 200 MMLU-Pro and 100 LiveCodeBench tasks | $5.5 |
| `b4` | Token-limit side check | under $0.5 |
| Total | | about $52 |

The harness projects with a factor of 1.5 on output tokens, so its own projection will be near $68 for the gate and near $60 for `b0` and `b1` together. If the dry run projects more than $65 for `b0` and `b1` together, stop and report before asking for anything.

Other facts from Gate 2A that matter here:

- `run_specs` in `build.py` reads only the calibration split, and `_runner` in `__main__.py` loads only calibration prompts. Runs on evaluation tasks need both extended.
- `configs/live.toml` allows at most 250 requests in a chunk. Keep that.
- The calibration answers of the five pilot arms are Gate 2A data (`results/live/pilot_scores.csv`, runs `p1` and `p2`, with their raw files under gate `2A`). Use them as they are. Do not buy them again.
- The worst case of one Opus request in a batch is about $0.08 on MMLU-Pro and $0.20 on LiveCodeBench. The worst-case rule will therefore send Opus in parts and wait for charges. That is intended. The run just takes longer.
- `[code_family]` in the config was decided with a 15 GB rule. The tests and the image are on disk now, so this gate needs Docker and 6 GB free instead.
- `haiku-off` was refused twice in 1,422 multiple-choice answers, with category `reasoning_extraction`. Anthropic's docs say that such a refusal calls for a different prompt, not a retry. The bank's prompt stays unchanged here, for comparability. A refusal scores 0, is counted, and is never retried.
- No effort level guarantees a thinking block. Zero thinking tokens is not an error.
- The API has no idempotency key for batches. The runner's reconcile step handles a lost answer. Do not weaken it.

Re-check prices, model ids, and the Batch API limits against the live docs before spending, as in Gate 2A. If one has changed, stop and report.

## Step 0. Setup and the three fixes

1. Search the knowledge graph for `Tollgate`, as the brief says.
2. Copy the updated `BRIEF.md` to `docs/BRIEF.md` and this file to `docs/gates/GATE-2B-PROMPT.md`.
3. `make test` must give 364 passed before you change anything.
4. Fix the fresh-clone failure. Prove it with a temporary clone or worktree that has no `data/` folder.
5. Fix `make submission` so that it builds from the tag `ee608-submission`, for example through a temporary worktree of the tag. Compare the member names and member contents of the new archive with `/Users/shauryadityasingh/Downloads/EE 608/Final Project/EE608_FinalProject_ssingh88_code.zip`. They must be equal. Do not change that file.
6. Check Docker (`docker info`) and the image `tollgate-code-grader:28fef95-3`. Rebuild the image from `infra/code-grader/` if it is gone, and run `experiments/live/sandbox_check.py` again if you rebuilt it.
7. Check free disk space. This gate adds about 2.1 GB of coding tests. If fewer than 6 GB are free, you may keep `data/live/bank/code_tests` on `/Volumes/ARCHIVE` behind a link, as in Gate 2A, when that drive is connected. Record what moved. If neither works, stop and ask. Do not delete anything that is not this project's own generated data. Keep this project's live data under 6 GB in total.

## Step 1. Tasks, flags, and the bank's answers on one ruler

No key is needed for this step.

1. **Extend the manifest.** Add LiveCodeBench evaluation tasks 301 to 967 in the same fixed order. A test must show that rebuilding the whole order reproduces every existing row of `configs/live_manifest.csv` unchanged. Commit the manifest before anything else in this step.
2. **Fetch.** Stream the prompts, the evaluation objects, and the bank's five answers for the new tasks with the existing hash-checked code. Check every prompt hash.
3. **Flags from the task text alone.** Write `configs/live_flags.csv` (`task_id`, `flag`, `rule`). No rule may look at any answer or score.
   - Coding, over all 1,055 tasks: `any_answer` (the statement accepts any valid answer, the rule that Gate 2A used for `says_any_answer_will_do`) and `malformed_test` (the shape scan from Gate 2A).
   - MMLU-Pro, over the 1,628 tasks in use: `damaged_option` (an option that reads as a clock time or a date where the other options are numbers or quantities, like "10:00 PM" in `mmlu_pro:9685`) and `duplicate_option` (two options with the same text).
   - A fault that Gate 2A found only by looking at answers gets the flag `found_from_answers`: `mmlu_pro:3725`, `livecodebench:arc188_c`, and any other task in `results/live/disputed_tasks.json` that no text rule catches. That flag is used only in one clearly labelled extra row.
   Commit this file before the first evaluation request.
4. **Grade the bank's answers yourself.** Run the frozen graders on the bank's five answers to every task in use. Multiple choice is instant. Coding is about 3,300 new answers in the container, one container at a time. Reuse the Gate 2A grades for the first 388 coding tasks. Commit `results/live/bank_scores.csv` (`task_id`, `model_id`, `quality_ours`, `quality_bank`, `cost_usd`, tokens). It holds no text.
5. **Parity again, on more data.** Add the larger comparison to `results/live/grader_parity.json` under a new key and keep the Gate 2A numbers. The targets stay 99.5% and 98%. If one is missed, stop and report.

## Step 2. The analysis plan and its code, before any evaluation answer exists

Fix the analysis first. Then nothing can be tuned after seeing results.

1. Write `docs/live/ANALYSIS-PLAN-2B.md`, one page, from the definitions below. Commit it before the first evaluation request. Any later change goes under "Deviations" with its reason.
2. Write the analysis as tested functions (for example `src/tollgate/live/routing.py`) with thin scripts in `experiments/live/`. Reuse `frontier`, `GroupMean`, `bank_split`, and the dual solver. Do not rewrite them.
3. Test on made-up matrices with known answers: a case where the router must beat the mix by a known amount, a weighted case checked against HiGHS, the interval's seed, and the two-sample oracle.
4. Rehearse the whole analysis on made-up data in a scratch folder, so that no made-up number touches the repo.

Definitions:

- **Workloads.** `mmlu_pro`, `livecodebench`, and `pooled`. The pooled workload weights each family by its share of the bank's evaluation split, 11,904 to 967. The problem is linear, so a weight is applied by scaling a task's row of quality and cost. The dual rule is unchanged, and every mean is a weighted mean.
- **Menus.** `claude6` is the six arms. `claude3` is one arm per model, chosen now: `haiku-med`, `sonnet-med`, `opus-xhigh`. `bank5` is the bank's five models. `all11` is both together.
- **Quality and cost.** Claude arms: this repo's grade and the list cost. Bank models: this repo's grade and the bank's recorded cost. The two costs are different kinds of number (see the Gate 2A report). Say so next to every `all11` result. `claude6` is the primary menu.
- **Reference.** `opus-xhigh` for the Claude menus and `all11`. `deepseek-v4-pro` for `bank5`, as in Gate 1.
- **Policies.** Each single arm. The best mix of single arms (the envelope). The family router and the category router (`GroupMean` keyed by family, and by family with subset: 14 MMLU-Pro categories and 3 coding difficulties). The oracle, as a ceiling only.
- **Protocols.** 60 random splits where 30% of each family fits and 70% is held out (`bank_split`, `BANK_SEEDS`). Cold start: fit on the 216 calibration tasks and score on every evaluation task.
- **Budgets.** `frontier.FRACTIONS` of the reference's mean cost. Where a budget is below the cheapest possible plan of a menu, report it as not feasible, as Gate 1 did for the bank.
- **Headline.** The gain of the category router over the best mix at 25% of the cost of `opus-xhigh`, on the pooled workload, over the 60 splits, on `claude6`. The same at 50% comes second.
- **Interval.** A bootstrap of the whole pipeline over tasks. Resample tasks with replacement inside each family, split again (10 splits per resample is enough), fit, solve, score. At least 1,000 resamples, a fixed seed, the 2.5th and 97.5th percentiles. Also give the spread over the 60 splits and call it a spread, not an interval.
- **Complete cases.** A task enters a matrix only if every arm of the menu has an answer for it. Count the tasks left out.

## Step 3. Config, the new arm, and the runs

1. `[caps]`: `gate = "2B"` and `usd = 70.00`. The ledger keeps gates apart. `make live-status` should show both gates.
2. Add `haiku-high`: `claude-haiku-5-5`, adaptive thinking, effort `high`. Guesses for output tokens: 1,000 on MMLU-Pro and 5,000 on LiveCodeBench. Check with the models endpoint that Haiku 5.5 accepts it. If it does not, drop the arm, say so, and go on with five.
3. Let a run name its split and its range of tasks. Runs:

| Run | Mode | Tasks | Arms | Sample |
|---|---|---|---|---|
| `b0` | batch | All 216 calibration tasks, then the 128 MMLU-Pro calibration tasks a second time | `haiku-high` | 0, then 1 |
| `b1` | batch | Evaluation: MMLU-Pro 1 to 1,500 and LiveCodeBench 1 to 967 | six | 0 |
| `b2` | batch | Evaluation: MMLU-Pro 1 to 200 and LiveCodeBench 1 to 100 | six | 1 |
| `b4` | batch | Every `b1` answer that was cut off by `max_tokens`, asked again with a limit of 64,000 | as needed | 0 |

4. **`b1` goes in four blocks.** A block is the next 375 MMLU-Pro tasks and the next 242 coding tasks, for all six arms. The last block takes the rest. Inside a block the cheapest arms go first, and the first chunk of the run goes alone, as in Gate 2A. A block is finished (answered, or given up after the allowed attempts) before the next one is sent. So at any moment the answers form a complete matrix on a prefix of the tasks.
5. **A stop rule on cost alone, fixed now.** After block 1 is charged, project the rest of the gate (`b1`, `b2`, `b4`) from the measured means. If spent plus that projection is over the cap, lower the MMLU-Pro target to the largest multiple of 250 that fits, keep all coding tasks, and say so. Never choose a size by looking at quality.
6. If money is short at the end, cut `b4` first, then the coding part of `b2`. Never cut `b1`.
7. Run the preflight, so that the token counter has measured prompts for the new arm and for evaluation tasks. Then print the dry run for every run: requests, projection, worst case.

## Step 4. Key check, one confirmation, and the new arm on the calibration tasks

1. Run the status command and the free API checks (`experiments/live/api_check.py`): models, prices against the pricing page, the new arm.
2. Ask Shaurya once, in plain words: "Gate 2B will now spend up to $70 on the Anthropic API for the full evaluation run. The expected bill is about $52. Start?" Continue only on a clear yes.
3. Send 3 single requests to `haiku-high` (2 MMLU-Pro, 1 coding) and check the accounting as in the Gate 2A smoke test.
4. Run `b0` and grade it. Add `haiku-high` to the calibration tables next to the other arms.
5. One rule, fixed now: if more than 25% of the 88 coding answers of `haiku-high` are cut off by the token limit, the arm answers MMLU-Pro only in `b1` and `b2`, and the report says so.

## Step 5. The main run

Run `b1` block by block. After each block:

- Charge it, and print spent, in flight, and the projection of the rest.
- Count refusals, cut-off answers, and failed requests per arm. If any arm is refused on more than 2% of a block, stop and ask. Something has changed.
- Grade the block's coding answers while the next block runs, one container at a time, so that the 6-second limit stays fair.

If the session has to end while batches are in flight, say so and stop. The next session resumes from the state files with the same commands.

## Step 6. The repeat run and the token-limit side check

1. Run `b2` after `b1`.
2. `b4`: ask again for every `b1` answer that stopped at `max_tokens`, with a limit of 64,000 tokens. Skip it if its projection is over $3. Grade these answers into a side table. They never enter the main matrices. They answer one question: how many points did the limit take from each arm?

## Step 7. Grading and the committed tables

1. Grade everything with the frozen graders.
2. Commit `results/live/eval_scores.csv` with the same columns as `pilot_scores.csv`, and the spend table for this gate. No prompt and no answer text.
3. Check that every task and arm of `b1` has exactly one row or is listed as given up.
4. The whole analysis must rebuild from git with `make live-report`. It may take a few minutes because of the bootstrap.

## Step 8. The routing analysis

Write `results/live/routing.json` (split it into several files if that reads better). Every number in the report cites its file and key.

1. **Single arms.** Per workload: quality with a Wilson interval, mean list cost, cost as a share of the reference, and the rates of cut-off, refused, and unreadable answers.
2. **Frontiers.** For each workload, menu, and protocol, at each budget: quality of the best mix, the family router, the category router, and the oracle. The gain of each router over the best mix. The interval for the headline and for the same number per family.
3. **Effort as a dimension.** The gain of `claude6` over `claude3` at equal budget, with its interval. Inside a model, on the same tasks: the quality difference with a paired interval, the cost ratio, the share of answers with any thinking, and the cut-off rate, for `haiku-off` to `haiku-med` to `haiku-high` and for `sonnet-low` to `sonnet-med`.
4. **Noise and the honest oracle.** Per arm and family, the share of tasks whose correctness changed between two samples (`b2`, plus `p1` with `p2`, plus `b0`). Then, on the tasks that have two samples for every arm: build the oracle on sample 0 and score it on sample 0 and on sample 1. The drop is the part of the oracle that was luck. Do the same for the category router as a control.
5. **Learning curve.** The headline at fit shares of 2%, 5%, 10%, 30%, and 50%. It shows how many graded tasks a router needs before it beats the mix.
6. **Optimizer's curse.** Planned against delivered quality at each budget, for both protocols, as in `experiments/17_optimizers_curse.py`.
7. **By category.** Quality and cost of every arm in each of the 17 groups, and the arm that the category router picks at 25% and 50%.
8. **The bank on this sample.** The `bank5` gain at 50% on these tasks, next to Gate 1's value on all tasks (`results/bank.json`). If they differ by more than the interval, find out why.
9. **Sensitivity.** The headline without the flagged tasks. The `bank5` and `all11` results with the bank's own scores in place of ours. One extra row without the `found_from_answers` tasks.
10. **Token limit.** From `b4`: per arm, how many cut-off answers become right with more room, and what that would add to its quality.
11. **Shadow price.** At each budget, the price in quality points per dollar, and in plain words: what one more right answer costs at that budget.

Claims. State the answer to the gate's question in one sentence, from the headline and its interval. If the interval includes zero, say that the data does not show a gain. Do not search the other analyses for a better number.

## Step 9. Figures, numbers, report, and finish

Figures in `figures/live/`, with the existing style and a CSV each:

1. The pooled frontier on `claude6`: single arms, best mix, category router with its band, oracle.
2. The same per family.
3. Effort: each model's arms joined by a line, on the same tasks.
4. Arms by category, as a heat map of quality.
5. The learning curve.
6. The oracle on one sample and on two.

Extend `docs/live/NUMBERS.md` and its generator to this gate.

Then follow "How a gate ends" in the brief. Name the files `docs/gates/GATE-2B-REPORT.md` and `docs/walkthroughs/GATE-2B-WALKTHROUGH.md`.

The report must include: the answer to the gate's question in its first paragraph, the spend table, the headline with its interval, every analysis of Step 8 in a short table, deviations, problems hit, disk used, and open questions. One open question must be whether more MMLU-Pro tasks are worth buying, with the interval now and the interval expected at 4,000.

The walkthrough must let Shaurya answer these in an interview: what a held-out split is and why there are 60, why the best mix of single models is the right baseline, how a weighted workload is solved without changing the solver, what a bootstrap interval is and why whole tasks are resampled, what the optimizer's curse looks like in these results, why an oracle built on one sample overstates what is possible, what effort changes and what it does not, why the analysis plan was committed before the answers existed, why broken tasks stayed in, and what the shadow price means in dollars.

Update `README.md`, `docs/DATA.md`, and `docs/live/SCHEMA.md`. Store durable decisions and gotchas on the `Tollgate` entity. Commit, push, and stop.

"Run it yourself" for this gate: `make test`, `make live-status`, `make live-report`.

## Stretch, only after everything above is done and under the cap

In this order. Neither sends a request.

1. **A text router.** The ridge predictor from Gate 1 on the text of the question alone, without the worked examples in the prompt. Compare it with the category router on the headline. Gate 4 will do this properly, so keep it small.
2. **A latency cap.** Model each arm's time per answer from the pilot's probe (time to first text plus output tokens over tokens per second). Add a cap on mean latency as a second linear constraint and show the frontier with and without it.

## Not in this gate

No warehouse, no MLflow, no service. No change to either grader. No change to `experiments/01` to `21`, their results, or their figures. No MMLU-Pro task beyond the first 1,500. No `opus-med`, no Fable 5.2. No new latency probe. No public release of anything.

## Owner setup (print this for Shaurya if something is missing)

1. **Console limit.** Open `platform.claude.com/spending/spend-limits`. Under **Workspace limits**, choose `tollgate` and raise the monthly limit from $30 to $80. Gate 2A used $7.48 of this month, and this gate may use up to $70.
2. **Docker.** Open Docker Desktop and wait until it says it is running.
3. **Disk.** At least 6 GB free, or the `ARCHIVE` drive connected.
