# Data

Two public datasets. Neither is stored in git. `make data` downloads them, checks every file against its published hash, and writes Parquet files to `data/processed/`. Everything after that reads Parquet only.

## RouterBench (0-shot)

| Item | Value |
|---|---|
| Source | Hugging Face `withmartian/routerbench`, file `routerbench_0shot.pkl` |
| Revision seen | `784021482c3f320c6619ed4b3bb3b41a21424fcb` (last modified Mar 27, 2024) |
| Size | 99,567,659 bytes |
| SHA-256 | `ba4f77f19517610a707c374e99322d7750c30fc4ae7ff5527888595a1e65d36d` |
| Content | 36,497 prompts from 86 task types (MMLU, GSM8K, MBPP, Hellaswag, Winogrande, MT-Bench and others). Each prompt is answered by 11 models from 2023. Each answer has a quality score in [0, 1] and a cost in dollars. |
| License | The dataset card states no license. We never redistribute the file. We only load it from Hugging Face and cite the paper. |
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
