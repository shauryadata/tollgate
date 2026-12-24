# Data

Two public datasets, and answers collected from Claude models on tasks of the second one. None of it is stored in git. `make data` downloads the two datasets, checks every file against its published hash, and writes Parquet files to `data/processed/`. Everything after that reads Parquet only. The Claude answers are described in the last section.

## RouterBench (0-shot)

| Item | Value |
|---|---|
| Source | Hugging Face `withmartian/routerbench`, file `routerbench_0shot.pkl` |
| Revision seen | `784021482c3f320c6619ed4b3bb3b41a21424fcb` (last modified Mar 27, 2024) |
| Size | 99,567,659 bytes |
| SHA-256 | `ba4f77f19517610a707c374e99322d7750c30fc4ae7ff5527888595a1e65d36d` |
| Content | 36,497 prompts from 86 task types (MMLU, GSM8K, MBPP, Hellaswag, Winogrande, MT-Bench and others). Each prompt is answered by 11 models from 2023. Each answer has a quality score in [0, 1] and a cost in dollars. |
| License | The dataset card states no license. I never redistribute the file. I only load it from Hugging Face and cite the paper. |
| Citation | Q. J. Hu, J. Bieker, X. Li, N. Jiang, B. Keigwin, G. Ranganath, K. Keutzer, S. K. Upadhyay. RouterBench: A Benchmark for Multi-LLM Routing System. arXiv:2403.12031, 2024. |

The file is a pandas pickle. Unpickling can run arbitrary code, so the file is never opened with `pickle.load` or `pandas.read_pickle`. `src/tollgate/data/safe_pickle.py` does two things:

1. It reads the pickle opcodes without running them and lists every name the file would import. The file imports exactly 11 names: pandas and numpy classes, four reconstruction helpers that pandas and numpy register for pickling, and `builtins.slice`.
2. It loads the file with an unpickler that refuses any import outside that exact list.

A whole-package allowlist would be too loose, because pandas and numpy also contain functions such as `pandas.read_pickle` and `numpy.load`. The tests check that a pickle calling `os.system` is rejected and never runs.

About 21% of quality scores are fractional (graded tasks such as MT-Bench). The rest are 0 or 1.

### Processed file

`data/processed/routerbench.parquet`, one row per prompt, in source order.

| Column | Meaning |
|---|---|
| `sample_id` | Source id |
| `eval_name` | Task type (86 values) |
| `prompt` | Prompt text as a string (`str(prompt)` of the source value) |
| `quality::<model>` | Quality in [0, 1], 11 columns |
| `cost::<model>` | Cost in dollars, 11 columns |

Model column order is the source order. It matters for exact reproduction, because `numpy.argmax` breaks exact ties toward the first column.

## LLM Routing Response Bank

| Item | Value |
|---|---|
| Source | Hugging Face `Lurume/llm-routing-response-bank` |
| Revision seen | `547beb31ecd8f12b116b87eb4f56feee73edda6c` (last modified Sep 17, 2026) |
| Content | 5 models from 2026 (deepseek-v4-pro, deepseek-v4-flash, glm-5.3, glm-5-3-flash, kimi-k2.7-code) on 13,059 evaluation tasks and 256 calibration tasks from four families: mmlu_pro, livecodebench, gpqa_diamond, aime. Quality is binary. Cost is the provider's billed dollars. |
| License | ODC-BY-4.0 terms with attribution to the dataset repository (planned final license per its LICENSE file). Per-family terms also apply: MMLU-Pro is MIT, LiveCodeBench problems remain the copyright of their platforms, AIME problems are copyright MAA and AoPS. GPQA rows are hash-only by design, and the GPQA source terms forbid publishing its examples in plain text. |
| Citation | The card says "To be added". Cite as: LLM Routing Response Bank, Hugging Face dataset `Lurume/llm-routing-response-bank`, revision `547beb3`, accessed Dec 12, 2026. |

| File | Bytes | Check | Handling |
|---|---|---|---|
| `scores_cal.jsonl` | 349,266 | git blob SHA-1 `3c6fdece...` | saved whole |
| `scores_eval.jsonl` | 12,952,125 | SHA-256 `09b7376e...` | saved whole |
| `responses_cal.jsonl` | 62,806,440 | SHA-256 `31262ff3...` | streamed |
| `responses_eval.jsonl` | 942,083,749 | SHA-256 `c0b9df2c...` | streamed |
| `tasks_cal.jsonl` | 414,668,199 | SHA-256 `f1edbe11...` | streamed |
| `tasks_eval.jsonl` | 4,135,614,754 | SHA-256 `14fc948d...` | streamed |

Full hashes are in `src/tollgate/data/response_bank.py`. Streamed files are hashed as the bytes arrive, and the Parquet output is written only after the hash matches. Only small fields are kept, so the 4.1 GB task file never touches the disk. A dropped connection resumes with an HTTP Range request.

### Processed files

| File | Rows | Columns |
|---|---|---|
| `bank_scores_{cal,eval}.parquet` | 1,280 / 65,295 | `task_id`, `family`, `model_id`, `quality`, `evaluator`, `kind` |
| `bank_responses_{cal,eval}.parquet` | 1,280 / 65,289 | `task_id`, `family`, `model_id`, `cost_usd`, `input_tokens`, `output_tokens`, `reasoning_tokens`, `cache_read_tokens`, `finish_reason`, `has_text` |
| `bank_tasks_{cal,eval}.parquet` | 256 / 13,059 | `task_id`, `family`, `subset`, `category`, `prompt_chars`, `prompt_head` (first 1,500 characters), `prompt_sha256` |

`family` is the source field `dataset`. `response_bank.load(split)` joins scores to costs and returns task-by-model matrices with tasks sorted by id and models sorted by name. Six evaluation cells have a score but no billing record. They are refusals scored 0. Their cost is filled with that model's mean cost within the family, as in the feasibility run. GPQA tasks have an empty prompt (166 evaluation, 32 calibration).

## Live Claude runs

Claude models answer tasks of the response bank, so every result joins to the bank's five models by task. The files below hold prompts, answers, and test cases, so all of `data/live/` is git-ignored. Small tables without any text are committed under `results/live/`.

### Prompts

Every request names its wording, in the column `prompt` of the tables.

| Wording | Used for | Text |
|---|---|---|
| `bank` | LiveCodeBench, and MMLU-Pro until Dec 23, 2026 | The bank's own prompt, word for word. Its hash is in the manifest. |
| `answer_only` | MMLU-Pro since Dec 23, 2026 | One line about the subject, the question and its options exactly as in the bank's prompt, and a request for one line with the letter. The template is in `configs/live.toml`, and `configs/live_prompts.csv` holds the hash of all 4,128 built prompts. |

The bank's MMLU-Pro prompt shows five worked examples and asks for step-by-step reasoning. Anthropic's safeguards began to refuse it on Dec 23 (`results/live/refusal_check.json`), so it is never sent again. Answers to the two wordings are different experiments. No table of arms, router, mix, or oracle pools them. The bank's five models answered the bank's prompt, so they are compared with Claude on LiveCodeBench only.

### Tasks

`configs/live_manifest.csv` fixes the tasks. It holds ids, an order, and prompt hashes. It was committed before any Claude answer existed, so tasks cannot be picked after seeing results.

| Family | Calibration tasks | Evaluation tasks listed | Used by Gate 2B |
|---|---|---|---|
| `mmlu_pro` | 128 | 4,000 | all 4,000 |
| `livecodebench` | 88 | 967 | all |

The order is stratified by subset with seed 608, so any prefix is a near-proportional sample. Gate 2A sent calibration tasks only. Gate 2B added coding tasks 301 to 967 in the same order, before any evaluation answer existed. It was planned with the first 1,500 MMLU-Pro tasks. Shaurya raised that to all 4,000 on Dec 23, for cost alone and before any evaluation answer to the new prompt existed. A test rebuilds the whole order and compares it with the file.

### What is kept from the bank

`python -m tollgate.live fetch-bank` streams the four task and response files again, checks the same hashes, and keeps the manifest tasks only.

| File in `data/live/bank/` | Content |
|---|---|
| `tasks_{cal,eval}.parquet` | The full prompt and the reference answer. A coding task points to its tests file. |
| `responses_{cal,eval}.parquet` | The five bank models' answers. They are used to check the graders against the bank's scores. |
| `code_tests/<task>.json.gz` | LiveCodeBench tests of all 1,055 coding tasks, still encoded as they arrived. |

`code_tests` holds most of the bytes (`results/live/disk_use_2b.json`), so it may be a link to a folder on another disk. That disk has to be connected when coding answers are graded. Nothing else needs it: `make live-report` works from the tables in git.

LiveCodeBench stores its private tests as a compressed pickle inside a text field. `src/tollgate/live/testcases.py` decodes them with an unpickler that allows no imports at all. The tests check that a field that calls `os.system` is refused and never runs. LiveCodeBench's code is under the MIT license. Its problems remain the copyright of their platforms, so neither problems nor tests are committed.

### Known faults in the tasks

Some tasks punish right answers. No score is changed because of them, and no task is dropped, so that scores stay comparable with the bank's. Two files list what is known.

**`configs/live_flags.csv`** was fixed before any of its tasks was asked in the evaluation. Its rules read the task alone, never an answer or a score. The analysis gives its headline once more without these tasks.

| Flag | Tasks | Meaning |
|---|---|---|
| `any_answer` | 17 | The statement accepts any of several valid answers, and the grader compares with one. |
| `any_order` | 5 | The same in other words: a result in any order, or any value with a property. |
| `malformed_test` | 1 | A test has an input of another shape than the rest, so a right program crashes on it. |
| `damaged_option` | 1 | One option reads as a clock time where the others are numbers. |
| `found_from_answers` | 2 | `mmlu_pro:3725` and `livecodebench:arc188_c`. Gate 2A found them by looking at answers, and no rule on the text catches them. They are left out only in one extra row that says so. |

Rules cover all 1,055 coding tasks and the 4,128 MMLU-Pro tasks in use. They flagged none of the 2,500 that joined on Dec 23. `experiments/live/flag_tasks.py` writes the file.

**`results/live/disputed_tasks.json`** is Gate 2A's check of the calibration tasks, with a proof for each fault: a formula for a wrong key, or an output that the task's own rules allow. It is not complete, because only suspicious tasks were checked.

### What the runs write

| Path | Content |
|---|---|
| `data/live/ledger.jsonl` | The spend ledger. Lines are only ever added. |
| `data/live/requests/`, `data/live/raw/` | What was sent, and the API's results as they came back. Thinking blocks are dropped before anything is saved (since Dec 23, 18:00 UTC). |
| `data/live/tables/` | `requests`, `responses`, and `grades`. Columns are in `docs/live/SCHEMA.md`. |
| `results/live/pilot_scores.csv` | Committed. One row per answer: score, stop reason, token counts, both costs, times. |
| `results/live/pilot_spend.csv`, `pilot_plans.csv` | Committed. Projected and billed cost per chunk, and the projection made before each run. |
| `results/live/pilot_bank.csv` | Committed. Score, cost, and token counts of the bank's five models on the calibration tasks, under the bank's ODC-BY-4.0 terms. |
| `results/live/eval_scores.csv`, `eval_spend.csv`, `eval_plans.csv` | Committed. The same three tables for Gate 2B. |
| `results/live/eval_token_limit.csv` | Committed. The answers that were cut off and asked again with more room. They are in no other table. |
| `results/live/refusal_check.json`, `probe_check.json`, `calibration_check.json`, `stop_rule.json` | Committed. The checks that decided whether the run went on: refusals, readable answers, and cost. |
| `results/live/refusals_since.json` | Committed. What was still refused after the MMLU-Pro prompt was changed, task by task. |
| `results/live/time_limit_again.json` | Committed. Every coding answer that the 6-second limit stopped since Gate 2A, the bank's and Claude's, graded once more on a quiet machine. |
| `results/live/stretch.json` | Committed. The two extras: a router that reads the question, and a cap on the mean time per answer. Neither is in the analysis plan. |
| `results/live/bank_scores.csv` | Committed. The bank's five models on every task in use, under our graders and with the bank's own score beside it. ODC-BY-4.0 terms. |

Our graders also score the bank's answers wherever the two share an analysis. One rule is stricter than the bank's: an answer that was cut off at its token limit is 0, as it is for Claude. The agreement is in `results/live/grader_parity.json`, key `gate_2b`.

`docs/live/SCHEMA.md` explains every column.

Two costs are stored and never mixed. List cost is token counts times the standard price. Billed cost is what was paid, which is half of that in a batch.
