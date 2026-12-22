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
| Run | Requests | Projected before the run | Billed |
|---|---|---|---|
| smoke | 18 | $0.6617 | $0.1333 |
| p1 | 1,080 | $4.4196 | $3.8314 |
| p2 | 640 | $2.8219 | $2.1729 |
| p3 | 60 | $0.6576 | $0.4293 |
| p4 | 150 | $1.3862 | $0.8889 |
| total | 1,948 | $9.9470 | $7.4559 |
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
| | MMLU-Pro | LiveCodeBench |
|---|---|---|
| Answers graded | 20,640 | 1,940 |
| Same score as the bank | 99.92% | 99.69% |
| Same, on the calibration tasks alone | 99.84% | 100.00% |
| deepseek-v4-flash | 99.90% | 99.23% |
| deepseek-v4-pro | 99.73% | 99.48% |
| glm-5-3-flash | 100.00% | 99.74% |
| glm-5.3 | 100.00% | 100.00% |
| kimi-k2.7-code | 99.95% | 100.00% |
| easy |  | 100.00% |
| medium |  | 99.85% |
| hard |  | 99.25% |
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
| Arm | haiku-off | haiku-med | sonnet-low | sonnet-med | opus-xhigh | opus-med |
|---|---|---|---|---|---|---|
| Tasks | 128 | 128 | 128 | 128 | 128 | 30 |
| Quality, 95% interval | 85.2% [78.0%, 90.3%] | 89.1% [82.5%, 93.4%] | 93.0% [87.2%, 96.3%] | 93.8% [88.2%, 96.8%] | 96.1% [91.2%, 98.3%] | 100.0% [88.6%, 100.0%] |
| Input tokens, mean | 1,928 | 1,930 | 1,930 | 1,930 | 1,930 | 1,940 |
| Output tokens, mean | 266 | 513 | 409 | 462 | 486 | 302 |
| Output tokens, median | 207 | 362 | 373 | 436 | 390 | 264 |
| Output tokens, 95th percentile | 663 | 1,448 | 785 | 856 | 1,120 | 528 |
| Output tokens, largest | 821 | 2,246 | 1,009 | 1,091 | 4,598 | 597 |
| Thinking tokens, mean | 0 | 271 | 75 | 110 | 148 | 0 |
| Thinking tokens, median | 0 | 158 | 50 | 80 | 0 | 0 |
| Thinking tokens, 95th percentile | 0 | 786 | 265 | 344 | 598 | 0 |
| Thinking tokens, largest | 0 | 1,759 | 542 | 486 | 4,119 | 0 |
| Answers with any thinking | 0.0% (0 of 128) | 90.6% (116 of 128) | 68.8% (88 of 128) | 97.7% (125 of 128) | 46.9% (60 of 128) | 0.0% (0 of 30) |
| List cost per task, mean | $0.000326 | $0.000449 | $0.00795 | $0.00848 | $0.0174 | $0.0138 |
| Billed cost per task, mean | $0.000163 | $0.000225 | $0.00397 | $0.00424 | $0.00872 | $0.00690 |
| Cut off by `max_tokens` | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 30) |
| Refused | 0.8% (1 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 30) |
| No answer could be read | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 30) |
| Failed API requests | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 128) | 0.0% (0 of 30) |
<!-- mmlu table end -->

### LiveCodeBench

<!-- code table start -->
| Arm | haiku-off | haiku-med | sonnet-low | sonnet-med | opus-xhigh | opus-med |
|---|---|---|---|---|---|---|
| Tasks | 88 | 88 | 88 | 88 | 88 | 30 |
| Quality, 95% interval | 79.5% [70.0%, 86.7%] | 87.5% [79.0%, 92.9%] | 94.3% [87.4%, 97.5%] | 93.2% [85.9%, 96.8%] | 94.3% [87.4%, 97.5%] | 100.0% [88.6%, 100.0%] |
| Quality, easy | 100.0% [87.9%, 100.0%] | 100.0% [87.9%, 100.0%] | 100.0% [87.9%, 100.0%] | 100.0% [87.9%, 100.0%] | 100.0% [87.9%, 100.0%] | 100.0% [72.2%, 100.0%] |
| Quality, medium | 80.0% [60.9%, 91.1%] | 96.0% [80.5%, 99.3%] | 100.0% [86.7%, 100.0%] | 100.0% [86.7%, 100.0%] | 100.0% [86.7%, 100.0%] | 100.0% [67.6%, 100.0%] |
| Quality, hard | 62.9% [46.3%, 76.8%] | 71.4% [54.9%, 83.7%] | 85.7% [70.6%, 93.7%] | 82.9% [67.3%, 91.9%] | 85.7% [70.6%, 93.7%] | 100.0% [75.8%, 100.0%] |
| Input tokens, mean | 669 | 671 | 671 | 671 | 671 | 695 |
| Output tokens, mean | 643 | 2,432 | 577 | 629 | 880 | 602 |
| Output tokens, median | 488 | 804 | 412 | 453 | 589 | 479 |
| Output tokens, 95th percentile | 1,631 | 10,040 | 1,726 | 1,549 | 2,059 | 1,438 |
| Output tokens, largest | 2,473 | 20,000 | 4,397 | 6,093 | 13,819 | 1,700 |
| Thinking tokens, mean | 0 | 1,805 | 110 | 151 | 312 | 0 |
| Thinking tokens, median | 0 | 0 | 0 | 0 | 0 | 0 |
| Thinking tokens, 95th percentile | 0 | 8,942 | 784 | 641 | 1,073 | 0 |
| Thinking tokens, largest | 0 | 20,000 | 2,600 | 4,421 | 12,352 | 0 |
| Answers with any thinking | 0.0% (0 of 88) | 47.7% (42 of 88) | 12.5% (11 of 88) | 18.2% (16 of 88) | 31.8% (28 of 88) | 0.0% (0 of 30) |
| List cost per task, mean | $0.000388 | $0.00128 | $0.00711 | $0.00763 | $0.0203 | $0.0148 |
| Billed cost per task, mean | $0.000194 | $0.000642 | $0.00356 | $0.00382 | $0.0101 | $0.00741 |
| Cut off by `max_tokens` | 0.0% (0 of 88) | 3.4% (3 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 30) |
| Refused | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 30) |
| No answer could be read | 3.4% (3 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 30) |
| Failed API requests | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 88) | 0.0% (0 of 30) |
<!-- code table end -->

### Effort levels on equal terms

The sixth arm answered only the first 30 tasks of each family. So this table shows every arm on those 60 tasks alone.

<!-- same tasks table start -->
| Arm | haiku-off | haiku-med | sonnet-low | sonnet-med | opus-xhigh | opus-med |
|---|---|---|---|---|---|---|
| LiveCodeBench: tasks | 30 | 30 | 30 | 30 | 30 | 30 |
| LiveCodeBench: quality | 90.0% [74.4%, 96.5%] | 96.7% [83.3%, 99.4%] | 96.7% [83.3%, 99.4%] | 96.7% [83.3%, 99.4%] | 100.0% [88.6%, 100.0%] | 100.0% [88.6%, 100.0%] |
| LiveCodeBench: list cost, mean | $0.000395 | $0.000990 | $0.00659 | $0.00684 | $0.0176 | $0.0148 |
| LiveCodeBench: output tokens, mean | 652 | 1,841 | 520 | 545 | 740 | 602 |
| LiveCodeBench: thinking tokens, mean | 0 | 1,228 | 72 | 80 | 193 | 0 |
| LiveCodeBench: answers with any thinking | 0.0% (0 of 30) | 46.7% (14 of 30) | 10.0% (3 of 30) | 13.3% (4 of 30) | 26.7% (8 of 30) | 0.0% (0 of 30) |
| MMLU-Pro: tasks | 30 | 30 | 30 | 30 | 30 | 30 |
| MMLU-Pro: quality | 90.0% [74.4%, 96.5%] | 96.7% [83.3%, 99.4%] | 100.0% [88.6%, 100.0%] | 100.0% [88.6%, 100.0%] | 100.0% [88.6%, 100.0%] | 100.0% [88.6%, 100.0%] |
| MMLU-Pro: list cost, mean | $0.000294 | $0.000387 | $0.00734 | $0.00794 | $0.0152 | $0.0138 |
| MMLU-Pro: output tokens, mean | 200 | 385 | 346 | 406 | 371 | 302 |
| MMLU-Pro: thinking tokens, mean | 0 | 178 | 48 | 87 | 69 | 0 |
| MMLU-Pro: answers with any thinking | 0.0% (0 of 30) | 86.7% (26 of 30) | 60.0% (18 of 30) | 96.7% (29 of 30) | 36.7% (11 of 30) | 0.0% (0 of 30) |
<!-- same tasks table end -->

### Run-to-run noise

<!-- noise table start -->
| Arm | haiku-off | haiku-med | sonnet-low | sonnet-med | opus-xhigh |
|---|---|---|---|---|---|
| Tasks asked twice | 128 | 128 | 128 | 128 | 128 |
| Correctness changed | 4.7% [2.2%, 9.8%] | 3.1% [1.2%, 7.8%] | 3.1% [1.2%, 7.8%] | 0.0% [0.0%, 2.9%] | 0.0% [0.0%, 2.9%] |
| Chosen letter changed | 7.8% [4.3%, 13.8%] | 4.7% [2.2%, 9.8%] | 3.9% [1.7%, 8.8%] | 0.8% [0.1%, 4.3%] | 0.0% [0.0%, 2.9%] |
| Quality, first time | 85.2% | 89.1% | 93.0% | 93.8% | 96.1% |
| Quality, second time | 86.7% | 87.5% | 94.5% | 93.8% | 96.1% |
<!-- noise table end -->

### Latency

<!-- latency table start -->
| Arm | haiku-off | haiku-med | sonnet-low | sonnet-med | opus-xhigh |
|---|---|---|---|---|---|
| LiveCodeBench: requests | 10 | 10 | 10 | 10 | 10 |
| LiveCodeBench: first visible text, median | 0.5 s | 0.6 s | 0.8 s | 0.8 s | 0.7 s |
| LiveCodeBench: first visible text, 95th percentile | 0.9 s | 6.7 s | 1.3 s | 2.1 s | 5.1 s |
| LiveCodeBench: whole answer, median | 1.5 s | 2.7 s | 2.4 s | 2.7 s | 4.1 s |
| LiveCodeBench: whole answer, 95th percentile | 5.8 s | 10.7 s | 5.1 s | 5.4 s | 9.2 s |
| LiveCodeBench: output tokens per second, median | 186 | 218 | 126 | 128 | 126 |
| MMLU-Pro: requests | 20 | 20 | 20 | 20 | 20 |
| MMLU-Pro: first visible text, median | 0.6 s | 1.0 s | 1.3 s | 1.5 s | 1.4 s |
| MMLU-Pro: first visible text, 95th percentile | 0.9 s | 2.9 s | 1.7 s | 2.5 s | 3.8 s |
| MMLU-Pro: whole answer, median | 1.3 s | 1.9 s | 2.9 s | 3.1 s | 3.6 s |
| MMLU-Pro: whole answer, 95th percentile | 2.3 s | 4.8 s | 4.5 s | 5.6 s | 7.3 s |
| MMLU-Pro: output tokens per second, median | 137 | 163 | 122 | 121 | 94 |
<!-- latency table end -->

### The bank's five models on the same tasks

<!-- bank table start -->
| Model | deepseek-v4-flash | deepseek-v4-pro | glm-5-3-flash | glm-5.3 | kimi-k2.7-code |
|---|---|---|---|---|---|
| LiveCodeBench: tasks | 88 | 88 | 88 | 88 | 88 |
| LiveCodeBench: quality | 78.4% [68.7%, 85.7%] | 90.9% [83.1%, 95.3%] | 88.6% [80.3%, 93.7%] | 85.2% [76.3%, 91.2%] | 84.1% [75.0%, 90.3%] |
| LiveCodeBench: cost per task, mean | $0.0352 | $0.0187 | $0.00631 | $0.0750 | $0.0323 |
| LiveCodeBench: output tokens, mean | 125,434 | 21,196 | 12,469 | 16,890 | 7,966 |
| MMLU-Pro: tasks | 128 | 128 | 128 | 128 | 128 |
| MMLU-Pro: quality | 89.8% [83.4%, 94.0%] | 89.1% [82.5%, 93.4%] | 89.8% [83.4%, 94.0%] | 87.5% [80.7%, 92.2%] | 89.1% [82.5%, 93.4%] |
| MMLU-Pro: cost per task, mean | $0.00178 | $0.00229 | $0.000385 | $0.00242 | $0.00646 |
| MMLU-Pro: output tokens, mean | 5,675 | 2,149 | 475 | 281 | 1,384 |
<!-- bank table end -->

The two costs are not the same kind of number. The bank's cost is the provider's bill in September 2026, at reasoning effort `high`, with cache discounts. Mine is the list price from token counts in December 2026, with no caching.

TBD-PILOT

## Plan for Part B

<!-- plan table start -->
| MMLU-Pro | LiveCodeBench | Arms | Projected bill | Fits $60 | Fits $100 | Fits $150 |
|---|---|---|---|---|---|---|
| 1,500 | 0 | 5 | $36.48 | yes | yes | yes |
| 1,500 | 150 | 5 | $40.26 | yes | yes | yes |
| 1,500 | 300 | 5 | $44.05 | yes | yes | yes |
| 2,000 | 0 | 5 | $48.26 | yes | yes | yes |
| 2,000 | 150 | 5 | $52.05 | yes | yes | yes |
| 2,000 | 300 | 5 | $55.83 | yes | yes | yes |
| 3,000 | 0 | 5 | $71.84 | no | yes | yes |
| 3,000 | 150 | 5 | $75.63 | no | yes | yes |
| 3,000 | 300 | 5 | $79.41 | no | yes | yes |
| 4,000 | 0 | 5 | $95.42 | no | yes | yes |
| 4,000 | 150 | 5 | $99.20 | no | yes | yes |
| 4,000 | 300 | 5 | $102.99 | no | no | yes |
| 1,500 | 0 | 6, with `opus-med` | $52.09 | yes | yes | yes |
| 1,500 | 150 | 6, with `opus-med` | $57.94 | yes | yes | yes |
| 1,500 | 300 | 6, with `opus-med` | $63.25 | no | yes | yes |
| 2,000 | 0 | 6, with `opus-med` | $68.63 | no | yes | yes |
| 2,000 | 150 | 6, with `opus-med` | $74.48 | no | yes | yes |
| 2,000 | 300 | 6, with `opus-med` | $79.79 | no | yes | yes |
| 3,000 | 0 | 6, with `opus-med` | $101.70 | no | no | yes |
| 3,000 | 150 | 6, with `opus-med` | $107.55 | no | no | yes |
| 3,000 | 300 | 6, with `opus-med` | $112.86 | no | no | yes |
| 4,000 | 0 | 6, with `opus-med` | $134.77 | no | no | yes |
| 4,000 | 150 | 6, with `opus-med` | $140.62 | no | no | yes |
| 4,000 | 300 | 6, with `opus-med` | $145.93 | no | no | yes |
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
