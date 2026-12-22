# Gate 2A report: live evaluation harness, grader parity, and pilot

TBD-SUMMARY

Every number below names its results file (in `results/`, add `.json`) and the key inside it. The tables are written by `experiments/live/live_numbers.py` from those files, and a test fails if they fall out of date. The full list is `docs/live/NUMBERS.md`.

## What was built

| Step | What exists now | Main files |
|---|---|---|
| 0. Setup | Tag `ee608-submission` on the submitted commit. The `anthropic` SDK, pinned. Docker answered and enough disk was free, so the coding tasks are on. | `uv.lock`, `configs/live.toml` |
| 1. Config and ledger | One file with arms, runs, prices, and caps. The key is read from `.env` by the harness alone. An append-only spend ledger with a cap that is checked before every request. | `configs/live.toml`, `src/tollgate/live/keys.py`, `ledger.py`, `costs.py` |
| 2. Manifest | The fixed task list, committed before any Claude answer. Full prompts, reference answers, and the bank's answers for those tasks, streamed and hash-checked. | `configs/live_manifest.csv`, `src/tollgate/live/bank.py` |
| 3. Harness | Request builder, batch runner, crash recovery, raw store, three typed tables, and a status command. All tested with a fake client. | `src/tollgate/live/runner.py`, `api.py`, `store.py`, `tables.py`, `docs/live/SCHEMA.md` |
| 4. Multiple-choice grader | Checked against the bank's scores, then frozen. | `src/tollgate/live/grading.py` |
| 5. Code grader | LiveCodeBench's own evaluator in a locked-down container, a test decoder that allows no imports, and a script that attacks the container. Checked against the bank's scores, then frozen. | `infra/code-grader/`, `src/tollgate/live/code_grader.py`, `testcases.py`, `experiments/live/sandbox_check.py` |
| 6. Checks and smoke test | Models, prices, and accounting compared with the live API. | `src/tollgate/live/preflight.py`, `experiments/live/api_check.py` |
| 7. Pilot | TBD-RUNS | `results/live/pilot_scores.csv` |
| 8. Results and plan | Pilot results, a costed plan for Part B, two figures, and the numbers page. All of it rebuilds from git with `make live-report`. | `experiments/live/pilot_report.py`, `pilot_figures.py`, `live_numbers.py` |

## Spend

<!-- spend table start -->
<!-- spend table end -->

Source: `live/pilot`, key `spend`. TBD-SPEND

## The facts table against what the API did

The table was checked three times on Dec 22: against the live docs, against the models endpoint and the pricing page, and against real answers in the smoke test (`live/api_check`, keys `models`, `prices`, `smoke`, and `checks`).

Everything in the table held. The smoke test sent 18 requests, 3 to each arm, before any batch. Every arm was accepted (`checks/every_arm_answered`). `haiku-off` used no thinking tokens, and every cache field was zero. The free token count equaled the billed input on all 18 (`largest_count_tokens_gap`). The ledger equaled tokens times price on each one (`checks/ledger_equals_usage`).

One result looked wrong, so I checked it before the pilot. `opus-xhigh` thought in only 1 of its 3 answers and wrote about as much as `opus-med`. The request was right: the two differ only in the effort value. The docs explain it: "No level guarantees a thinking block." Effort sets how readily the model thinks. Three tasks cannot show whether it matters. The table "Effort levels on equal terms" below can.

The docs also say things that the table does not, and that shaped the harness or the results:

1. **`xhigh` wants more room than this gate gives it.** For Opus 5.6 at `xhigh`, the effort page says to start at a `max_tokens` of 64,000. The gate fixes 8,000 and 20,000. Answers cut off by that limit score 0 and are counted.
2. **A batch has no idempotency key and no label.** So a batch made just before a crash can only be found by its time and its number of requests. The harness does that.
3. **The contents of a batch are checked only when it ends.** The docs advise testing the request shape with single requests first. The smoke test does that for every arm.
4. **Batches can go slightly over a spend limit set in the Console.** The limit in the ledger is the one that holds.
5. **Batches reject `fallbacks`,** the server-side retry of a refused request on another model.
6. **A prompt that asks for written reasoning can be refused.** The guide for Opus 5.6 lists this (category `reasoning_extraction`). The bank's multiple-choice prompt asks the model to think step by step. The prompt stays unchanged, and refusals score 0 and are counted. TBD-REFUSALS

## Grader parity

<!-- parity table start -->
<!-- parity table end -->

Source: `live/grader_parity`. The targets, set before looking, were 99.5% for multiple choice and 98% for code.

### Multiple choice

20,623 of 20,640 answers get the bank's score, 99.918% (keys under `mmlu_pro`: `agree`, `cells`, `agreement`). All 17 disagreements score 1 here and 0 in the bank (`counts`). They have two causes (`disagreement_causes`):

- 16 answers say "the correct answer is (X)" or "the best answer is (X)". The gate's rule accepts any "answer is (X)". The bank wants the words "the answer is".
- 1 answer gave the right letter, kept writing, and was cut off by the token limit. The bank scores a cut-off answer 0. So do the live runs, as the prompt asks.

A rule that insists on "the answer is" would agree with the bank on all but one answer (`a_stricter_rule_not_used`). I did not switch to it. The prompt fixes the rule, the target was already met, and those 16 answers are right.

In 98 answers neither grader finds a letter, and both score them 0. 38 of them end in a letter in some other form, such as a box or bold type, and 32 of those letters are right (`no_letter_read`). So a model that ignores the requested format loses points that it earned. This applies to Claude's answers too, and the pilot table counts them.

### Code

1,934 of 1,940 answers get the bank's score, 99.69% (keys under `livecodebench`: `agree`, `cells`, `agreement`). On the 88 calibration tasks that the pilot uses, all 440 agree (`per_split/cal`). No answer that the bank passed fails here (`counts/ours_0_bank_1`).

The 6 disagreements all passed every test here and score 0 in the bank (`disagreements`). None is a timeout on this machine. They look like timeouts on the bank's machine. To test that, I ran every answer that had passed here and had needed 3 seconds or more in total again, with 3 seconds per test instead of 6 (`slow_answers`). This is a diagnostic. No grade uses it, and the limit stays at 6.

| Answers that passed here | Bank scores 1 | Bank scores 0 |
|---|---|---|
| Every test needs less than 3 s | 1,654 | 0 |
| At least one test needs more than 3 s | 8 | 6 |

So every disagreement is a program that comes within a factor of two of the limit, and the bank failed none of the others. A slower machine at the bank explains this. The bank publishes neither its hardware nor a reason for each failure, so I cannot prove it. The effect is small and has one direction: a slow answer has a slightly better chance here than it had in the bank.

6 other answers hit the 6-second limit here. The bank scores all of them 0 as well (`time_limit`).

Grading all 1,940 answers took 13 minutes inside the evaluator, one container at a time (`evaluator_seconds`). The slowest task took 72 seconds (`longest_task_seconds`). The image is 326 MB (`image_bytes`).

## Pilot

These are calibration tasks, so they show what an answer costs and how the arms behave. They cannot support a claim about routing, and none is made.

### MMLU-Pro

<!-- mmlu table start -->
<!-- mmlu table end -->

### LiveCodeBench

<!-- code table start -->
<!-- code table end -->

### Effort levels on equal terms

The sixth arm answered only the first 30 tasks of each family. So this table shows every arm on those 60 tasks alone.

<!-- same tasks table start -->
<!-- same tasks table end -->

### Run-to-run noise

<!-- noise table start -->
<!-- noise table end -->

### Latency

<!-- latency table start -->
<!-- latency table end -->

### The bank's five models on the same tasks

<!-- bank table start -->
<!-- bank table end -->

The two costs are not the same kind of number. The bank's cost is the provider's bill in September 2026, at reasoning effort `high`, with cache discounts. Mine is the list price from token counts in December 2026, with no caching.

TBD-PILOT

## Plan for Part B

<!-- plan table start -->
<!-- plan table end -->

Source: `live/plan`, key `plans`. TBD-PLAN

## Deviations from the prompt

1. **The two Opus arms.** You asked for "opus 5.6 med to extra and opus low to opus med". I read "extra" as the API's effort value `xhigh`, the level between `high` and `max`. So the full-coverage arm is `opus-xhigh`, and the arm that only P3 prices is `opus-med`. Wherever the prompt says `opus-med` or `opus-low`, read those two. You confirmed `xhigh` before the first paid request.
2. **The cap is $30, not $25.** You raised it when you approved the spending, before anything was sent (`configs/live.toml`, `caps`). The owner setup also asks for a Console limit of $30 a month. I cannot see that limit. A higher cap would need it raised too.
3. **A rule for cut-off answers.** You did not want the answer limit to distort the results. So I committed a rule before any Claude answer existed (`experiments/live/cutoff_check.py`). In P1, `opus-xhigh` first answers only the first 20 tasks of each family. If 2 or more of the 20 reach `max_tokens` in either family, `high` takes its place and has to pass the same test. If `high` fails too, `medium` takes its place, as in the original plan. TBD-CUTOFF
4. **Stricter cap rules.** The prompt's rule compares projections with the cap. The harness also applies it to the worst case, where every answer runs to `max_tokens`. And a run other than P1 starts only if its whole projection fits. Both can only refuse more than the prompt asks, never less. P1 goes as far as the cap allows, cheapest arms first, and every part of it satisfies both rules.
5. **The first chunk of each run goes alone.** The API checks a batch's contents only when it ends, so one cheap chunk goes first.
6. **`sortedcontainers` is in the grading image.** The prompt asks for only the packages the evaluation code needs. One bank answer with full marks imports `sortedcontainers`, so the bank's grader had it. Without it, that answer failed here.
7. **The job folder is mounted read-only, with one writable file inside.** The prompt asks for one mounted job folder. This is that folder, with less allowed. The reason is under "Problems hit".
8. **More columns and three more small tables in git.** `pilot_scores.csv` also has the chosen letter, which the noise measure needs, and the family, status, attempts, outcome, and time sent. `pilot_spend.csv`, `pilot_plans.csv`, and `pilot_bank.csv` hold what the spend and bank tables need. None holds a prompt or an answer.
9. **Plans with the sixth arm pay for its missing calibration tasks.** P3 covers part of the calibration set. A Part B with that arm needs the rest too, so those plans include them.
10. **No server-side fallback for refusals.** Anthropic's guidance suggests it by default, but batches reject it, and it would mix two models in one arm. A refusal scores 0 and is counted.
11. **The figure style module makes missing folders.** `save()` in `src/tollgate/viz/style.py` now creates `figures/live/`. The course figures are unchanged.

## Problems hit

1. **Two holes in the grading container.** While writing down what each flag does, I found that the job folder could be written. Code could have filled the Mac's disk with many files, and it could have written an output file that said it had passed and then stopped the grader. I first showed that both worked. Then I closed them: the folder is read-only, one output file can be written up to 64 MB, and the output counts only if the grader ends normally. Both attacks are now part of `experiments/live/sandbox_check.py`. The parity result is from the closed version.
2. **A price check that read the wrong table.** The first run of `experiments/live/api_check.py` reported a price difference. It had read the fast mode prices as batch prices, because both tables have the same shape. The prices were right. The script now reads each table under its own heading, with a test for this case.
3. **Free disk space moved by gigabytes during the session.** It fell from about 13 GB to 3.3 GB at the lowest point I saw. The parts I could identify were macOS swap files and another session's temporary files, not this project. I then moved this project's largest folder, the coding tests, to your SSD (see "Disk use").
4. **A missing letter came back from Parquet as NaN.** Grading a second time then failed. The tables are now read as plain rows, with a test.
5. **One commit went out with a lint error** (ef8119b). The next commit fixed it. Since then every commit follows a full `make test`.

TBD-PROBLEMS

## Disk use

TBD-DISK

## Tests

TBD-TESTS

## Open questions for you

TBD-QUESTIONS

## Run it yourself

```
make test
make live-status
make live-report
```

`make test` runs ruff and every test. `make live-status` shows the key, Docker, the spend, and the progress of each run, and sends nothing. `make live-report` rebuilds the pilot results, the figures, and `docs/live/NUMBERS.md` from the tables in git.
