# Gate 2C: Opus at lower effort, cost at equal quality, and the escalation test

You are working for Shauryaditya Singh on the Tollgate project. Read `BRIEF.md` in this same folder in full before doing anything. It was updated on Dec 24, 2026, after Gate 2B. Its standing rules apply to this whole session.

Then read these in the repo at `~/projects/tollgate`: `docs/gates/GATE-2B-REPORT.md`, `docs/live/ANALYSIS-PLAN-2B.md` with both amendments, `docs/live/SCHEMA.md`, `configs/live.toml`, and everything in `src/tollgate/live/`. This gate reuses all of them.

## Goal

Gate 2B answered its question. A category router beats the best mix of single arms by 0.7 points at 25% of Opus's cost and by 1.2 points at 50%. The gain is real and small. The same gate showed where larger effects sit. The prompt changed cost by a factor of 3 to 7. Effort changed the price of Haiku and Sonnet and not their quality.

This gate asks three questions. Each has one number that the plan fixes before its data is read.

- **A. Does Opus need `xhigh` effort on these tasks?** Every budget in this project is a share of the cost of `opus-xhigh`, and Opus has never answered the evaluation tasks at a lower effort. Two more arms, `opus-low` and `opus-med`, answer the same tasks. This part spends money.
- **B. What is the router worth in money?** Gate 2B's result in other units: how much the best mix must spend to reach the quality that the router delivers. No request.
- **C. Can the cheap call say when to escalate?** The oracle, scored on second answers, still beats the best mix by 3.1 points at 25%. This part tests whether signals from Haiku's own answer capture some of that. No request. A rough check by the reviewer says probably not. The gate finds out properly and says why.

A result of "no gain" is a result. Report whatever the data says.

Only part A spends money. The hard cap of this gate is **$50**, enforced by the ledger and separate from Gates 2A and 2B. The expected bill is about $32. The gate creates no account and makes nothing public. Stop when it is finished. Do not start another gate.

## What the review of Gate 2B found

An independent check on Dec 24, from the files in git on a second machine:

- Commit `905f14b`, pushed, clean. 90 commits, all by Shaurya, no attribution line, no key in history, EE 608 paths untouched since the tag. Lint clean. 505 tests pass there and 5 skip (they wait for data or the tag).
- Ledger: Gate 2A $7.4801 for 2,548 requests. Gate 2B $42.2367 for 32,686 requests. Nothing open.
- The single-arm table rebuilds exactly from `results/live/eval_scores.csv`: 24,835 rows, 4,967 tasks, no duplicate, no missing cell.
- The headline, derived again with separate code and other seeds: +0.70 at 25%, +1.11 at 50%, and -0.50 at 100% for the category router. +0.53 and +0.57 for the family router. It matches the report.

Gate 2B stands. The review also computed three things that the report does not have. They are rough and have no interval. This gate measures them properly.

1. **The headline in money.** To match what the router delivers at 25% of Opus's cost, the best mix needs about 31%. At 50% it needs about 67%. So the router is about 19% and 25% cheaper at equal quality (mean of 60 splits).
2. **Opus at medium effort.** The Gate 2A pilot (`p3`) has `opus-med` on 30 MMLU-Pro and 30 coding tasks, under the old prompt. It was right on all of them, at about 80% and 75% of the cost of `opus-xhigh` on the same kind of task. In the main run about 72% of what Opus costs on an MMLU-Pro task is output, and nearly all of that output is thinking (155 of 164 tokens on average).
3. **Escalation.** On MMLU-Pro tasks 1 to 3,000 and coding tasks 243 to 967, in manifest order, the length of Haiku's thinking does find its errors. On MMLU-Pro the accuracy of `haiku-med` falls from 95% in the lowest tenth to 67% in the highest. But the stronger arms are also right less often there, and they cost more: `opus-xhigh` costs 2.8 times its mean on the top tenth. So the gain per dollar of escalating is nearly the same in every tenth. A quick learned version (12 splits, logistic regression and boosting) gained nothing over a router that knows only the category, and a control with shuffled signals did as well. The reviewer did not look at MMLU-Pro tasks 3,001 to 4,000 or coding tasks 1 to 242 for this.

## Answers to your open questions

1. **The remaining 7,904 MMLU-Pro tasks.** Not bought. They would narrow the interval and not move the estimate. The money goes to the Opus arms.
2. **Is a router worth building.** Part B answers it in money. Keep both routers in the analysis. What gets served is decided at the API gate.
3. **Effort levels.** Keep them, and extend them to Opus. That is part A.
4. **Empty thinking blocks in the old raw files.** Remove them. The brief says that a thinking block is never stored, and that covers a block with a signature and no text. Step 0 says how.
5. **The coding tests.** They stay on the `ARCHIVE` drive. The internal disk is too tight for them.

## Decisions for this gate

- **The new arms.** `opus-low`: `claude-opus-5-6`, adaptive thinking, effort `low`. `opus-med`: already in `configs/live.toml`, effort `medium`. Check both with the models endpoint.
- **The same requests.** The prompts are those of the main run, byte for byte. Check every built prompt against `configs/live_prompts.csv` before it is sent. Same token limits, same graders, same flags. Nothing in a request changes except the arm.
- **The same tasks.** All 4,967 evaluation tasks, sample 0, in the same four blocks. A second sample on the same 500 and 200 tasks as `c2`. Before both, the calibration tasks: 128 MMLU-Pro twice and 88 coding once. An answer of `p3` may be reused only if its request was the same in every field. Otherwise buy it again.
- **The menus.** `claude5` stays exactly as it is, with its headline. `wide` is `claude5` plus every new Opus arm that finishes. All budgets stay shares of the cost of `opus-xhigh`, so every number compares with Gate 2B.
- **The refusal rule, as coded.** A first chunk of at most 50 per arm and family, and 2% per chunk. An arm that the rule stops in either family leaves `wide`. Its answers stay as a record. No rewording and no retry.
- **The protocol.** 60 splits, 30% fitted, pooled weights 11,904 to 967, and the bootstrap of the whole pipeline with all copies of a task on one side and the interval centered on the estimate. As in Gate 2B, from the same code.
- **Tracking.** MLflow with a local file store, for part C. `mlruns/` is git-ignored. A small export of the runs is committed.

## Numbers to plan with

What `opus-xhigh` was billed in Gate 2B under the same prompts, at batch prices:

| Run | Tasks | Billed |
|---|---|---|
| Main run, MMLU-Pro | 4,000 | $9.13 |
| Main run, LiveCodeBench (`b1` and `c1`) | 967 | $8.43 |
| Second sample | 500 and 200 | $2.81 |
| Calibration, MMLU-Pro twice | 256 | $0.56 |
| Calibration, LiveCodeBench (Gate 2A pilot) | 88 | $0.89 |
| One Opus arm at `xhigh`, all of it | | about $21.80 |

Two arms at the price of `xhigh` would cost about $43.60. Both should cost less. Expect `opus-med` near 80% of `xhigh` and `opus-low` below that, so about $32 in all. The calibration prices both arms before the main run starts.

The cap rules of the ledger apply as they are. If the projection after the calibration says that both arms do not fit under $50, stop and ask Shaurya. Do not shrink the task list or drop an arm on your own.

December stands at $49.72 in the `tollgate` workspace. Its Console limit is $80. Shaurya raises it before the paid part (see the owner setup).

## Step 0. Setup

1. Search the knowledge graph for `Tollgate`, as the brief says.
2. Copy the updated `BRIEF.md` to `docs/BRIEF.md` and this file to `docs/gates/GATE-2C-PROMPT.md`.
3. `make test` must pass in full before you change anything.
4. Check Docker, the grading image, the `ARCHIVE` drive behind the link, and free disk space. The 3 GB guard stays.
5. Make sure that Gate 2B is under the finished caps, so that nothing more can be sent for it.
6. The old raw files. Remove every thinking block from the raw results that were bought before Dec 23, 18:00 UTC. Write the cleaned file beside the original, check that every other field of every record is equal, then replace the original. Record the files and the counts under `results/live/`. Do not print or copy what a block holds.
7. Add `mlflow`, pinned, in a dependency group of its own. Add `mlruns/` to `.gitignore`.

## Step 1. The plan and its code, before any evaluation number of this gate is read

Write `docs/live/ANALYSIS-PLAN-2C.md`. It fixes everything below. Build and test the code on made-up data and on the calibration tasks only. Commit and push the plan and the code before the first evaluation request of a new arm, and before part B or C reads an evaluation row.

Say plainly in the plan what was known when it was written: all of Gate 2B's results for the five arms, and the reviewer's three rough numbers above. Part C is therefore not a blind test. The report says so too.

After the plan is committed, do not add signals, predictors, or cut-offs because of a result. If something looks worth trying, put it under the open questions.

### Part A. Opus at lower effort

- Per arm, per family and pooled: quality with its interval, list cost, billed cost, thinking tokens, cut-offs, refusals. The same table as Gate 2B, with seven arms.
- **Each new arm against `opus-xhigh`** on the same tasks: the difference in pooled quality with a 95% interval from a bootstrap over tasks, and the ratio of costs. The margin is fixed at one point. State two things for each arm: whether the interval excludes 0, and whether it lies above -1.0.
- **Every effort step of every model** (Haiku `med` to `high`, Sonnet `low` to `med`, Opus `low` to `med` to `xhigh`): the added cost for one more right answer, beside the shadow price of each budget (`live/routing` `shadow_prices`). A step is worth its price at a budget only if one more right answer costs less through the step than the budget's shadow price.
- **The number of part A:** the best mix of `wide` minus the best mix of `claude5` at 25% of the cost of `opus-xhigh`, pooled, with its interval. The same at 50% comes second. Also 10%, 75%, and 100%, and each family alone.
- The category router and the family router on `wide` against the best mix of `wide`, with the Gate 2B protocol: gains, intervals, picks, shadow prices.
- The oracle on `wide`, scored on its own answers and on second answers.
- The frontier figure with both menus.

### Part B. Cost at equal quality

- The definition. Take the quality that a router delivers at a budget, exactly as the headline of Gate 2B measures it. Find the lowest mean cost at which the best mix reaches that quality on the same test side. The saving is one minus the budget over that cost. Mean of the 60 splits, interval from the same bootstrap as the headline.
- If the best mix cannot reach the router's quality at any cost, record that, and report in how many splits it happened.
- **The number of part B:** the saving of the category router at 25% on `claude5`. The same at 50% comes second. Also 10% and 75%, the family router, and both routers on `wide`.
- On `claude5` this is added after the results were known. It is the same result in other units, and the report says exactly that.

### Part C. The escalation router

- **The policy.** Every task goes to the probe `haiku-med` first. The probe is always paid. Then the policy keeps that answer, or sends the task to one stronger arm of the menu and pays that too. The choice is the dual rule of Gate 1 on predictions per task: take the option with the largest predicted quality minus price times predicted added cost. The price is set on the fitted side to meet the budget. Score it with the same function that scores the category router.
- **The signals.** They come from the probe's own response or from the task, never from a grade: thinking tokens, output tokens, input tokens, whether it thought at all, whether the token limit cut it off, whether the answer parsed, the family, and the category. For coding also the task's public tests, run on the probe's code in the locked container: all passed, share passed, timed out. Public tests only. The hidden tests are never a signal. If the bank does not mark which tests are public, leave this signal out and say so. Commit the outcomes as a small table.
- **The predictors.** Primary: logistic regression on the signals and the category, one model per option for "this answer is right", and a model of the mean cost of each stronger arm on this task. Cost rises with difficulty, so the arm's overall mean is not enough. Secondary: gradient boosting on the same inputs. A table of group means by category and three levels of thinking length, shrunk toward the category mean. And the primary with a second probe, `haiku-high`, whose agreement with the first is one more signal and whose cost is also always paid. Everything is fitted on the fitted side only, the scaling and the cut points included.
- **The number of part C:** the gain of the primary escalation router over the category router at 25%, pooled, menu `claude5`, mean of 60 splits, with the bootstrap interval. The same at 50% comes second. Also against the best mix, on `wide`, and each family alone. Secondary predictors get the spread over the 60 splits and no interval. Naming the best of them afterwards as the result would be biased, so the report does not do it.
- **Controls.** The signals shuffled among the tasks of one family. Escalation at random at the rate the policy used, to the same arms. The category router with the probe paid on every task, which shows what asking Haiku first costs. The oracle on second answers as the ceiling.
- **How good the predictions are,** on test sides: AUC, Brier score, and a reliability table for "the probe is right". The error of the predicted cost.
- **Why.** Per family, by tenth of the probe's thinking tokens: the accuracy of each arm, the cost of each arm relative to its own mean, and the gain per dollar of escalating to it. One figure.
- **A guarantee.** On a part of the fitted side that the model was not fitted on, pick the largest set of tasks, by a threshold on the predicted "the probe is right", whose kept answers are wrong at most 5% of the time with 95% confidence, by an exact binomial bound. On test sides report the share kept, the error among the kept, and how often the bound held over the splits.
- **More and less data.** The number of part C with 10%, 50%, and 70% fitted.
- **The second sample.** Score the policy again on the 700 tasks that have a second answer. It reads the second answer's signals and is graded on second answers.
- **Asking twice.** On those 700 tasks, when the two answers of `haiku-med` differ: how often each is right, and how often each stronger arm is right. A table, no policy.
- **MLflow.** One run per menu, predictor, and fit share, with its parameters, the metrics above, and the figure. Export the runs to `results/live/escalation_runs.csv`.

### Checks on made-up data

As `interval_check` did for Gate 2B. In a world where the signals carry nothing, the escalation router shows no gain over the category router. In a world with a known gain, it finds it. Random escalation lands on the line between the two arms. The equal-quality saving is zero when the router equals the mix. Commit the checks with the plan.

## Step 2. Config and dry run

Add the arm `opus-low`, the menu `wide`, and Gate 2C with its cap of $50. Add three runs: `d0` (calibration), `d1` (main run, same blocks as `c1`), and `d2` (second sample, same tasks as `c2`). The dry run prints the estimate for each. Send nothing yet.

## Step 3. Key check, one confirmation, and the calibration

1. Run the status command and the free API checks: models, prices against the pricing page, both new arms.
2. Ask Shaurya once, in plain words: "Gate 2C will now spend up to $50 on the Anthropic API for two more Opus arms. The expected bill is about $32. Is the Console limit of the tollgate workspace raised to $110? Start?" Continue only on a clear yes.
3. Send 3 single requests to each new arm (2 MMLU-Pro, 1 coding) and check the accounting as in the earlier smoke tests.
4. Run `d0` and grade it. Add both arms to the calibration tables. Print the projection for `d1` and `d2`.

## Step 4. The main run and the second sample

1. `d1`, block by block, both arms. Then `d2`.
2. Grade the coding answers one container at a time, with the same 6-second limit. Nothing heavy runs beside the containers. If memory or disk runs short, collect what is out, wait, and go on with the same command.
3. Append to `results/live/eval_scores.csv` with the same columns. Update `docs/live/SCHEMA.md`.
4. An answer that the 6-second limit stopped while memory was short gets the same second try as in Gate 2B, by the same rule.

## Step 5. Parts B and C on `claude5`

These need no new answer, so they can run while batches are out, but not beside the grading containers. Run the public tests for the probe first.

## Step 6. Everything on `wide`

When `d1` and `d2` are graded: part A in full, then parts B and C again on `wide`.

## Step 7. Figures, numbers, report, and finish

1. Figures with the repo's one style, each with the CSV behind it: the frontier with both menus, the effort steps against the shadow prices, the saving at equal quality, the escalation router with its controls, and the "why" figure.
2. `docs/live/NUMBERS.md`: every new value with its file and key.
3. `docs/gates/GATE-2C-REPORT.md`. Lead with the three numbers and their intervals, in the order A, B, C. Then what they mean for someone who pays an API bill. Then everything else, the deviations, the problems, and the open questions.
4. `docs/walkthroughs/GATE-2C-WALKTHROUGH.md`, at beginner level: what effort is, what "cost at equal quality" means and why it is the same result as "points at equal cost", what escalation is, what AUC, the Brier score, and a reliability table say, what the binomial bound guarantees and what it does not, and what MLflow keeps. With likely interview questions and short answers.
5. A "run it yourself" list of at most three commands. One of them opens the MLflow page.
6. Update the README's results section from the numbers page.
7. Store the durable facts on the `Tollgate` entity. Commit, push, and stop.

## Not in this gate

No warehouse, no service, no scheduler. No change to either grader, to the prompts, or to the flags. No change to `claude5`, its headline, or any Gate 2B number. No MMLU-Pro task beyond the 4,000. No `opus-high`, no Opus with thinking off, no other provider, no Fable 5.2. No arm sends a request for part B or C. No public release of anything.

## Owner setup (print this for Shaurya if something is missing)

1. **Console limit.** Open `platform.claude.com/spending/spend-limits`. Under **Workspace limits**, choose `tollgate` and raise the monthly limit from $80 to $110. December stands at $49.72, and this gate may use up to $50.
2. **Docker.** Open Docker Desktop and wait until it says it is running.
3. **The `ARCHIVE` drive.** Connect it. The coding tests live there.
4. **Memory.** Close Chrome while coding answers are graded. In Gate 2B the Mac ran short of memory three times, and restarting Chrome fixed the last one.
