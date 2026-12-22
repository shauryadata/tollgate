# Gate 2A: live evaluation harness, grader parity, and pilot

You are working for Shauryaditya Singh on the Tollgate project. Read `BRIEF.md` in this same folder in full before doing anything. It was updated on Dec 22, 2026. Its standing rules apply to this whole session.

Then read these in the repo at `~/projects/tollgate`: `docs/gates/GATE-1-REPORT.md` (including the Gate 1b section), `docs/DATA.md`, `src/tollgate/data/response_bank.py`, `src/tollgate/data/download.py`, `src/tollgate/data/safe_pickle.py`, `src/tollgate/evaluate/frontier.py`, and `experiments/16_bank.py`. Gate 2 builds on them.

## Goal

Gate 1 found that routing gains little on the 2026 response bank, because its five models score within 2.7 points of each other. Gate 2 asks whether that changes with current Claude models, measured first-hand. The arms are (model, effort) pairs on Haiku 5.5, Sonnet 5.6, and Opus 5.6. The tasks are the bank's own tasks with the bank's own prompts, so the new results join to the bank's five models row by row. Cost comes from real token usage.

Gate 2 has two parts. This prompt is Part A only.

- **2A (this session).** Build the harness and its spend guard. Verify the graders against the bank's published scores. Run a pilot on the bank's calibration tasks. Write a costed plan for the full run.
- **2B (a later session with its own prompt).** The full run on the planned sample and the routing analysis. Do not start it.

This gate spends real money for the first time. Its hard cap is **$25**, enforced in code. It replaces the brief's default daily cap for this gate only. The gate creates no account and makes nothing public.

Most of this gate needs no API key. Steps 0 to 5 run without one. Do them first, so the key is needed only at Step 6.

## Facts checked on Dec 22, 2026

I checked these against the live docs, the dataset, and the repo. Start from them. Re-check each API fact when you first use it. If one has changed, stop and report before spending.

### Repo

- `main` is at `7578971`, clean, pushed, 28 commits, all authored by `shauryadata`, no attribution lines. That commit is the EE 608 submission.
- `experiments/run_all.py` runs every file matching `experiments/[0-9][0-9]_*.py`. The glob is not recursive. Gate 2 scripts go in `experiments/live/`, so `make ee608` never runs them.
- `make test` gives 156 passed. `data/processed/` holds the bank's scores, usage, and the first 1,500 characters of each prompt. It does not hold full prompts, reference answers, or response texts.

### Anthropic API

| Topic | Fact |
|---|---|
| Model IDs | `claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-opus-5-6` |
| Standard price per million tokens, input and output | Haiku 5.5 $0.10 and $0.50 (prompts up to 100k tokens). Sonnet 5.6 $2 and $10. Opus 5.6 $4 and $20 |
| Batch API | 50% off input and output. At most 100,000 requests or 256 MB per batch. Results are not in request order, match on `custom_id`. `custom_id` must match `^[a-zA-Z0-9_-]{1,64}$`. A batch expires after 24 hours. Results stay downloadable for 29 days. Only `succeeded` results are billed, not `errored`, `canceled`, or `expired` |
| Thinking | Sonnet 5.6 and Opus 5.6 always think (adaptive). `{"type": "disabled"}` returns a 400 on them. Haiku 5.5 thinks by default and accepts `{"type": "disabled"}` at effort `high` or lower |
| Effort | `output_config.effort`, one of `low`, `medium`, `high`, `xhigh`, `max`. The default is `medium` on all three models |
| Thinking cost | Thinking tokens are billed as output tokens. `usage.output_tokens` includes them. `usage.output_tokens_details.thinking_tokens` is the thinking part. Thinking text is not returned by default (`display` is `"omitted"`) |
| Sampling | `temperature`, `top_p`, and `top_k` are not accepted in API version `2026-10-21`. Outputs cannot be made deterministic, so run-to-run noise must be measured |
| Output limit | `max_tokens` covers thinking and text together. The Python SDK refuses a non-streaming `max_tokens` above 21,333 |
| Caching | Prompt caching happens only when a request carries `cache_control`. Send none. Cache token fields should then be 0 |
| Token counting | `client.messages.count_tokens` is free and returns an estimate. The current tokenizer gives about 30% more tokens than older ones for the same text |
| Limits | Start tier: 4,000 requests per minute per model. A request that hits a spend limit set in the Console returns a 400 |
| Claude Code | If `ANTHROPIC_API_KEY` is set in the environment, Claude Code bills that key instead of the subscription. This project never uses that variable name |

Doc pages (read the current page, not memory, before writing API code):

- `https://platform.claude.com/docs/en/about-claude/models/overview`
- `https://platform.claude.com/docs/en/about-claude/pricing`
- `https://platform.claude.com/docs/en/build-with-claude/batch-processing`
- `https://platform.claude.com/docs/en/build-with-claude/effort`
- `https://platform.claude.com/docs/en/build-with-claude/thinking/reference/configuration`
- `https://platform.claude.com/docs/en/build-with-claude/thinking/pricing`
- `https://platform.claude.com/docs/en/build-with-claude/token-counting`
- `https://platform.claude.com/docs/en/api/rate-limits`
- `https://platform.claude.com/docs/en/api/errors`

### Response bank

- Task records (`tasks_cal.jsonl`, `tasks_eval.jsonl`) have `task_id`, `dataset`, `subset`, `category`, `source`, `prompt`, `evaluation`, `prompt_sha256`. For MMLU-Pro, `evaluation` is like `{"answer": "I", "kind": "multiple_choice", "labels": "ABCDEFGHIJ"}`. For LiveCodeBench, it is `{"kind": "livecodebench_official", "metadata": ..., "private_test_cases": ...}` and is several megabytes per task.
- Response records have `text`, `finish_reason`, `usage`, `official_usd`, `requested_max_tokens`, and `reasoning_effort`. The bank's models ran at reasoning effort `high`.
- MMLU-Pro prompts are five worked examples plus the question, about 4,800 characters, ending with "Answer: Let's think step by step." They ask the model to finish with "the answer is (X)".
- The bank scored MMLU-Pro with "helm exact-answer parser". It scored LiveCodeBench with `lcb_runner.evaluation.compute_code_generation_metrics.codegen_metrics`, code extracted by `lcb_runner.utils.extraction_utils.extract_code(LMStyle.OpenAIChat)`, repository `LiveCodeBench/LiveCodeBench` at commit `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24`, 6 seconds per test.
- Calibration split: 128 MMLU-Pro tasks and 88 LiveCodeBench tasks (28 easy, 25 medium, 35 hard). Evaluation split: 11,904 MMLU-Pro tasks in 14 categories and 967 LiveCodeBench tasks (294 easy, 358 medium, 315 hard).
- Task ids contain colons (`mmlu_pro:100`, `livecodebench:1873_A`), so they cannot be used as a `custom_id`.
- The two families used here are `mmlu_pro` and `livecodebench`. AIME has 22 tasks, too few to support a number. GPQA has no prompt text in the bank.

### This Mac

- The internal disk had about 13 GB free on Dec 22. Treat disk space as a hard constraint.
- I could not tell whether Docker is installed.

## Arms

| Arm id | Model | Thinking | Effort | Pilot coverage |
|---|---|---|---|---|
| `haiku-off` | `claude-haiku-5-5` | `{"type": "disabled"}` | `medium` | all calibration tasks |
| `haiku-med` | `claude-haiku-5-5` | adaptive (leave the field out) | `medium` | all calibration tasks |
| `sonnet-low` | `claude-sonnet-5-6` | adaptive | `low` | all calibration tasks |
| `sonnet-med` | `claude-sonnet-5-6` | adaptive | `medium` | all calibration tasks |
| `opus-med` | `claude-opus-5-6` | adaptive | `medium` | all calibration tasks |
| `opus-low` | `claude-opus-5-6` | adaptive | `low` | a 60-task subset, only to price it |

Every request is one user message holding the bank's prompt, unchanged. No system prompt, no tools, no `cache_control`, no sampling parameters. Always send `output_config.effort` explicitly, so the stored request records it. `max_tokens` is 8,000 for MMLU-Pro and 20,000 for LiveCodeBench. A response cut off by `max_tokens` is scored 0 and counted.

Fable 5.2 is left out. At $8 and $40 per million tokens it would dominate the budget.

## Cost definitions

Keep two costs for every response, and never mix them.

- **List cost.** `(input_tokens * input_price + output_tokens * output_price) / 1e6` at standard prices. This is what a live request would cost. It is the `c_ij` the optimizer will use.
- **Billed cost.** What this run paid. For a batch it is half the list cost.

Prices live in one config file with the source URL and the date checked. Nothing else in the code may contain a price.

## Step 0. Setup

1. Search the knowledge graph for `Tollgate` and `EE 608`, as the brief says.
2. Tag the submission: `git tag ee608-submission 7578971` and push the tag.
3. Copy the updated `BRIEF.md` to `docs/BRIEF.md` and this file to `docs/gates/GATE-2A-PROMPT.md`.
4. Add dependencies and pin them: the current `anthropic` SDK, and nothing else unless a step needs it. Use `tomllib` for config files.
5. Run `df -h /` and `docker info`. Set one flag, `CODE_FAMILY`, to true only if Docker answers and at least 15 GB are free. Record both findings. If the flag is false, the LiveCodeBench work in Steps 2, 5, and 7 is skipped, and the report says so plainly. Do not install Docker yourself. Do not delete anything to make space.
6. `make test` must still give 156 passed before you change anything.

Keep this gate's disk use under 4 GB, and say in the report how much it used.

## Step 1. Config, prices, and the ledger

1. `configs/live.toml`: the arms table, `max_tokens` by family, prices with source URL and date, and the caps.
2. `.env.example` with one line, `TOLLGATE_ANTHROPIC_API_KEY=`. The real `.env` is already git-ignored.
3. Key handling. The harness reads `TOLLGATE_ANTHROPIC_API_KEY` from `.env` itself and passes it to `anthropic.Anthropic(api_key=...)`. It never prints the key, never logs it, and never puts it on a command line. Do not open, `cat`, or `grep` the `.env` file in this session. If `ANTHROPIC_API_KEY` is set in the environment, the harness refuses to run and says why.
4. Spend ledger: an append-only file under `data/live/` with one line per estimate and per actual charge. The cap check is `actual spend + projected cost of batches in flight + projected cost of the next chunk <= cap`. If it fails, the harness refuses to submit.
5. Every command that can spend is a dry run by default. It prints the request count and the projected billed cost, then exits. It spends only with `--execute`. Paid commands are not Makefile targets.

Projection before the first measurements: input tokens from `count_tokens` on a few prompts per family, and these output-token guesses per request. They are guesses. Replace them with measured means times 1.5 as soon as an arm has data.

| Arm | MMLU-Pro | LiveCodeBench |
|---|---|---|
| `haiku-off` | 400 | 1,500 |
| `haiku-med` | 800 | 3,000 |
| `sonnet-low`, `opus-low` | 600 | 3,000 |
| `sonnet-med`, `opus-med` | 1,000 | 5,000 |

## Step 2. Task manifest

1. Calibration tasks: all 128 MMLU-Pro and, if `CODE_FAMILY`, all 88 LiveCodeBench.
2. Evaluation candidates, fixed now so that Part B cannot pick tasks after seeing results. Work from `data/processed/bank_tasks_eval.parquet`, which already has every task's family and subset. Within each family, shuffle each `subset` with `numpy.random.default_rng(608)` (subsets in sorted order), give every task the key `(rank + 0.5) / subset size`, and sort by key, then by task id. Any prefix of that order is then a near-proportional stratified sample. Keep the first 4,000 MMLU-Pro tasks and, if `CODE_FAMILY`, the first 300 LiveCodeBench tasks. Part B will use a prefix.
3. Stream the four task and response files once each with the existing hash-checked streamer. Keep, for manifest tasks only: the full prompt, the `evaluation` object, and the five bank responses (`text`, `finish_reason`). Store them under `data/live/bank/`. Never store a whole source file. LiveCodeBench `evaluation` objects are about 4 to 5 MB each. Keep them compressed as they arrive, and keep them only if `CODE_FAMILY`.
4. Check `sha256(prompt)` against `prompt_sha256` for every kept task. Any mismatch stops the step.
5. Commit `configs/live_manifest.csv` with `task_id`, `family`, `subset`, `split`, `order`, and `prompt_sha256`. Ids and hashes only. No prompt text in git.

## Step 3. Harness core, tested without the network

Build `src/tollgate/live/` in small pieces, each with tests that use a fake client. No test may need a key, the network, or Docker.

1. **Request builder.** Arm and task in, request parameters out. A stable `custom_id` such as `p1-sonnet-med-000123-s0`, plus a stored map back to `(run, arm, task_id, sample_index)`.
2. **Batch runner.** Submit in chunks of at most 250 requests. Cheapest arms go first, so a mistake shows up cheaply. Poll with backoff. Download results. Retry only requests that ended `errored`, `expired`, or `canceled`.
3. **Idempotent resume.** This is the part that protects the money. A chunk that already has a batch id is never submitted again. Write the intent to submit before the call and the batch id after it. After a crash, reconcile with `client.messages.batches.list()` before submitting anything, so a batch created just before the crash is found and adopted, not duplicated. Check the docs first for an idempotency key or batch metadata that makes this simpler. Test the crash window with the fake client.
4. **Raw store.** Every result line exactly as returned, gzip, under `data/live/raw/`.
5. **Tables.** `requests`, `responses`, and `grades` as Parquet under `data/live/tables/`. `responses` holds status, stop reason, input, output, thinking, and cache token counts, both costs, and timings where measured. It holds a hash and a length of the text, not the text. Write `docs/live/SCHEMA.md` with every column. Gate 3 will load these tables into a warehouse, so name columns carefully and keep types strict.
6. **Status command.** `python -m tollgate.live status` prints: key present (yes or no), Docker available, free disk, ledger total, cap, and batches in flight. Add `make live-status` for it.

Tests to include: the cost arithmetic against hand-computed cases, the cap refusing a chunk that would cross it, resume after a simulated crash at each point, `custom_id` format and uniqueness, the tables' schema, the refusal when `ANTHROPIC_API_KEY` is set, a scan of tracked files for `sk-ant-`, and a check that `run_all.py` still finds exactly scripts 01 to 21.

## Step 4. Multiple-choice grader, checked against the bank

1. Write the MMLU-Pro grader. It takes the last "answer is (X)" in the response (case-insensitive, parentheses optional, X among the task's labels). No answer found means quality 0 and `parse_ok = False`. Never guess at random.
2. Parity check. Grade the bank's own stored responses for every manifest MMLU-Pro task and all five models (about 20,600 cells). Compare with the bank's `quality`. A cell with no response text counts as 0, as in the bank. Report agreement overall and per model, and save every disagreement with the tail of the response under `data/live/`.
3. Target: at least 99.5% agreement. If it is lower, find the cause. Change the parser only for a reason you can state, and report what changed and why.
4. Freeze the grader in a commit before any Claude response is graded. The same code then grades Claude.

Write `results/live/grader_parity.json`.

## Step 5. Code grader in a container, checked against the bank

Only if `CODE_FAMILY`. Otherwise write `results/live/code_family_status.json` with the reason and move on.

Two kinds of untrusted input meet here: code written by models, and a third-party grading repo. Both run only inside a container.

1. `infra/code-grader/Dockerfile`: a pinned Python base image, the LiveCodeBench repo checked out at commit `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24`, and only the packages its evaluation code needs. The network is used at build time only.
2. Run every grading job with no network, a read-only root, a temp filesystem, a memory limit, a CPU limit, a process limit, all capabilities dropped, and a non-root user. Mount one job folder that holds only that job's inputs and outputs. Never mount the repo or the home folder.
3. Test cases. Read the dataset loader at the pinned commit to learn how `private_test_cases` is encoded. I expect base64, then zlib, then a pickle of a JSON string, but verify it. If there is a pickle layer, decode it only with a restricted unpickler that allows no imports at all, and add a test that a crafted pickle calling `os.system` is rejected. Never call the repo's own loader on these fields. Look at one record's keys first, and use every test list it carries, the way the official `get_evaluation_sample` builds its input. Decode one task at a time into its job folder and delete it after grading.
4. Use the bank's extractor and metric inside the container: `extract_code` with `LMStyle.OpenAIChat`, then `codegen_metrics`, 6 seconds per test. One solution gets quality 1 or 0.
5. Parity check. Grade the bank's stored responses for every manifest LiveCodeBench task and all five models (about 1,940 solutions). Compare with the bank's `quality`. Report agreement overall, per model, and per difficulty, and say how many disagreements are timeouts. Target: at least 98%. Timing differs between machines, so some timeout flips are expected. Do not change the time limit to chase agreement. Report what you find.
6. Record how long grading takes and how much disk the image uses.

Add the result to `results/live/grader_parity.json`. Freeze the grader in a commit before Step 7.

## Step 6. Key check, one confirmation, and a smoke test

1. Run the status command. If the key is missing, print the "Owner setup" block at the end of this file, stop, and wait. Everything before this step should already be committed and pushed.
2. With the key present, check the facts table against the API: retrieve the three models, read their thinking capabilities, and compare `configs/live.toml` prices with the pricing page. Any difference stops the gate.
3. Ask Shaurya once, in plain words: "Gate 2A will now spend up to $25 on the Anthropic API for a smoke test, a pilot, and a latency probe. Start?" Continue only on a clear yes.
4. Smoke test, synchronous, well under $1: 2 MMLU-Pro and 1 LiveCodeBench calibration task on each of the six arms (MMLU-Pro only if not `CODE_FAMILY`). Read the answer from the text blocks only. Thinking blocks may be present and empty. Check that every arm is accepted, that `haiku-off` reports zero thinking tokens, that the cache token fields are zero, that `count_tokens` is close to the billed input tokens, and that the ledger matches the usage fields to the cent. Fix anything wrong before the pilot.

## Step 7. Pilot

All on calibration tasks. Everything through the Batch API except the latency probe.

| Run | Tasks | Arms | Purpose |
|---|---|---|---|
| P1 | All calibration tasks (128 MMLU-Pro, plus 88 LiveCodeBench if `CODE_FAMILY`) | the five full-coverage arms | Quality, tokens, and cost per arm and family |
| P2 | The 128 MMLU-Pro calibration tasks again | the same five | Run-to-run noise |
| P3 | The first 30 MMLU-Pro and first 30 LiveCodeBench calibration tasks (60 MMLU-Pro if not `CODE_FAMILY`) | `opus-low` | Price the sixth arm |
| P4 | The first 20 MMLU-Pro and first 10 LiveCodeBench calibration tasks, synchronous, streaming, one request at a time | the five full-coverage arms | Time to first text token, total time, output tokens per second |

Rough expectation: $10 to $18 in total. If the ledger's projection for the remaining runs would cross $25, cut P3 first, then P4, then P2, and say so.

Grade everything with the frozen graders. If a batch is still processing when the session has to end, say so and stop. The next session resumes from the state files.

## Step 8. Pilot results and the plan for Part B

Scripts go in `experiments/live/`. They read a compact scores table that you commit, `results/live/pilot_scores.csv` (task id, arm, run, sample index, quality, parse flag, stop reason, token counts, both costs, timings). It contains no prompt or response text. The analysis must be rebuildable from git alone. Add `make live-report` for it.

`results/live/pilot.json`:

1. Per arm and family (and per difficulty for LiveCodeBench): count, quality with a Wilson 95% interval, mean, median, 95th percentile and maximum of input, output, and thinking tokens, mean list cost per task, and the rates of truncation, refusal, parse failure, and API error.
2. Run-to-run noise per arm from P1 and P2: the share of tasks whose correctness changed, and the share whose chosen letter changed.
3. Latency per arm from P4, with the count, the date and time, and a note that it was one laptop on one network.
4. The same calibration tasks for the bank's five models, side by side: quality and cost. State the caveats next to the table. The bank's cost is the provider's bill in September 2026 at reasoning effort `high`, with cache discounts. Mine is list price from token counts, with no caching, in December 2026.
5. Spend: projected against actual, per run, and the total against the cap.

Do not report any routing gain, frontier, or oracle from the calibration tasks. About 216 tasks cannot support one.

`results/live/plan.json`: the projected billed cost of Part B for MMLU-Pro sample sizes 1,500, 2,000, 3,000, and 4,000, LiveCodeBench sizes 0, 150, and 300, with and without `opus-low`. Use the pilot's mean billed cost per task for each arm and family, times 1.25 for safety. Add the calibration tasks already paid for as zero, a repeat run on 10% of the tasks, and a latency probe of the same size as P4. Mark which plans fit $60, $100, and $150. Recommend one, and give the reason in two sentences.

Two figures in `figures/live/`, with the existing style module and a CSV each: quality against mean list cost per arm and family with the bank's models on the same axes, and the token breakdown per arm (input, visible output, thinking).

`docs/live/NUMBERS.md`, generated, with every value's file and key, like the EE 608 one.

## Step 9. Finish

Follow "How a gate ends" in the brief. Name the files `docs/gates/GATE-2A-REPORT.md` and `docs/walkthroughs/GATE-2A-WALKTHROUGH.md`.

The report must include: the spend table, every difference between the facts table above and what the API actually did, both parity results with their disagreements explained, the pilot table, the plan table with your recommendation, deviations, problems hit, disk used, and open questions.

The walkthrough must let Shaurya answer these in an interview: what the Batch API is and why it fits evaluation, how the spend guard works and what the crash window is, why the cost fed to the optimizer is list price and not what was paid, why effort is treated as part of the arm, how a grader is validated against known scores, why model-written code runs in a container and what each run flag does, why a pickle inside a dataset field is dangerous, and what run-to-run noise does to an "oracle" computed from one sample.

Update `README.md` and `docs/DATA.md` for the new folders and the new data. Store durable decisions and gotchas on the `Tollgate` entity. Commit, push, and stop.

"Run it yourself" for this gate: `make test`, `make live-status`, `make live-report`.

## Stretch, only after everything above is done and under the cap

A judge check. Ask `haiku-off` to decide whether a response's final answer matches the reference letter, with a JSON verdict through structured outputs (`output_config.format`). Run it on 600 MMLU-Pro pilot responses that include every parse failure. Report agreement with the deterministic grader, Cohen's kappa, and the confusion table, and say how many parse failures the judge would have scored as correct. The judge's verdicts never enter the scores table. This is practice in validating an LLM judge against known labels.

## Not in this gate

No routing analysis on live data. No evaluation-split requests. No warehouse, no MLflow, no service. No change to `experiments/01` to `21`, their results, or their figures. No Fable 5.2. No public release of anything.

## What Part B will do (context only, so the interfaces fit)

Run the chosen arms on a prefix of the evaluation candidates, with a repeat run and a latency probe. Build the quality and list-cost matrices for the Claude arms. Reuse the Gate 1 frontier code and both bank protocols (60 random splits, and the cold start from the calibration tasks) for three menus: the bank's five models, the Claude arms, and all of them together. Measure what effort adds as a routing dimension, and how much of the single-sample oracle survives when the choice is made on one sample and scored on another.

## Owner setup (print this for Shaurya when the key or Docker is missing)

**API key, about 5 minutes.**

1. Open `platform.claude.com/settings/workspaces`. Click **Create workspace**. Name it `tollgate`.
2. Open `platform.claude.com/spending/spend-limits`. Under **Workspace limits**, choose `tollgate`. Set the monthly spend limit to $30.
3. Open `platform.claude.com/keys/api-keys`. Click **Create key**. If it offers other ways to connect, click **Somewhere else**. Link the key to yourself, set **Scope** to `tollgate`, and pick any expiration (30 days is fine). Copy the key.
4. In Terminal: `cd ~/projects/tollgate && nano .env`. Type `TOLLGATE_ANTHROPIC_API_KEY=` and paste the key right after the equals sign, with no spaces. Press Ctrl+O, Enter, then Ctrl+X.
5. Never paste the key into a chat.

**Coding tasks, optional, about 15 minutes.** They need Docker, and at least 15 GB of disk space still free after Docker is installed. Free the space first (aim for 20 GB or more). Then install Docker Desktop from `docker.com`, open it once, and wait until it says it is running. Without this, the gate runs the multiple-choice tasks only.
