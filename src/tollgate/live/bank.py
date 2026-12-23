"""Which bank tasks the live runs use, and the parts of the bank those tasks need.

The manifest is fixed and committed before any Claude response exists, so the full run cannot pick tasks
after seeing results. It holds ids and hashes only.

The four source files are streamed once. Only manifest tasks are kept: the full prompt, the `evaluation`
object, and the five bank responses. LiveCodeBench `evaluation` objects stay encoded exactly as they arrive,
because their test cases are pickles and only the code grader may decode them.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.data.download import stream_jsonl
from tollgate.data.response_bank import BASE_URL, FILES, SPLITS, processed_path
from tollgate.live.config import LIVE_DATA, MANIFEST_FILE, Config

SEED = 608
EVAL_CANDIDATES = {"mmlu_pro": 4000, "livecodebench": 967}  # 967 is all of them
MANIFEST_COLUMNS = ["task_id", "family", "subset", "split", "order", "prompt_sha256"]
BANK_DIR = LIVE_DATA / "bank"
MIN_FREE_BYTES = 3e9


class BankError(RuntimeError):
    """The bank does not hold what the manifest says it should."""


def stratified_order(tasks: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """Order one family's tasks so that every prefix is a near-proportional sample of its subsets.

    Each subset is shuffled, then a task's key is its rank as a fraction of its subset, (rank + 0.5) / size.
    Sorting by that key takes the same fraction of every subset at any cut-off.
    """
    rng = np.random.default_rng(seed)
    parts = []
    for subset in sorted(tasks["subset"].unique()):
        ids = np.sort(tasks.loc[tasks["subset"] == subset, "task_id"].to_numpy(str))
        parts.append(pd.DataFrame({"task_id": rng.permutation(ids), "key": (np.arange(len(ids)) + 0.5) / len(ids)}))
    order = pd.concat(parts).sort_values(["key", "task_id"])["task_id"]
    return tasks.set_index("task_id").loc[order].reset_index()


def build_manifest(config: Config) -> pd.DataFrame:
    parts = []
    for split in SPLITS:
        tasks = pd.read_parquet(processed_path("tasks", split))
        for family in config.families:
            rows = stratified_order(tasks[tasks["family"] == family])
            if split == "eval":
                rows = rows.head(EVAL_CANDIDATES[family])
            parts.append(rows.assign(split=split, order=np.arange(len(rows))))
    manifest = pd.concat(parts, ignore_index=True)[MANIFEST_COLUMNS]
    if manifest["task_id"].duplicated().any() or manifest.isna().any().any():
        raise BankError("the manifest has a duplicate task or a missing value")
    return manifest


def load_manifest(file: Path = MANIFEST_FILE) -> pd.DataFrame:
    """The committed manifest. `task_index`, its row number, is what goes into a custom_id."""
    manifest = pd.read_csv(file, dtype={"task_id": str, "prompt_sha256": str})
    return manifest.assign(task_index=np.arange(len(manifest)))


def tests_file(task_id: str, directory: Path = BANK_DIR) -> Path:
    return directory / "code_tests" / f"{task_id.replace(':', '_')}.json.gz"


def _check_disk(folder: Path) -> None:
    """Asks about the folder that gets the bytes, which may be a link to another disk."""
    if shutil.disk_usage(folder).free < MIN_FREE_BYTES:
        raise BankError(f"less than {MIN_FREE_BYTES / 1e9:.0f} GB is free, stopping before the disk fills")


def _write_parquet(rows: list[dict], out: Path) -> None:
    part = out.with_name(out.name + ".part")
    pd.DataFrame(rows).to_parquet(part, index=False, compression="zstd")
    os.replace(part, out)


def extract_tasks(split: str, manifest: pd.DataFrame, directory: Path = BANK_DIR, stream=stream_jsonl) -> Path:
    """Keep the prompt and the evaluation object of every manifest task in one split."""
    name = f"tasks_{split}.jsonl"
    wanted = manifest[manifest["split"] == split].set_index("task_id")
    rows, pending = [], []
    (directory / "code_tests").mkdir(parents=True, exist_ok=True)
    for record in stream(BASE_URL + name, FILES[name]["sha256"], FILES[name]["size"]):
        task_id = record["task_id"]
        if task_id not in wanted.index:
            continue
        prompt, evaluation = record["prompt"], record["evaluation"]
        digest = hashlib.sha256(prompt.encode()).hexdigest()
        if not digest == record["prompt_sha256"] == wanted.at[task_id, "prompt_sha256"]:
            raise BankError(f"{task_id}: the prompt does not match its published hash")
        if record["dataset"] == "livecodebench":
            out = tests_file(task_id, directory)
            _check_disk(out.parent)
            part = out.with_name(out.name + ".part")
            with gzip.GzipFile(part, "wb", compresslevel=1, mtime=0) as f:
                f.write(json.dumps(evaluation).encode())
            pending.append((part, out))
            evaluation = {"kind": evaluation["kind"], "tests_file": out.name}
        rows.append({"task_id": task_id, "family": record["dataset"], "prompt": prompt,
                     "evaluation": json.dumps(evaluation)})
    # The streamer checks the source file's hash after its last line, so nothing is final before this point.
    missing = set(wanted.index) - {r["task_id"] for r in rows}
    if missing or len(rows) != len(wanted):
        raise BankError(f"{name}: {len(missing)} manifest tasks not found, {len(rows)} rows for {len(wanted)} tasks")
    for part, out in pending:
        os.replace(part, out)
    _write_parquet(rows, directory / name.replace(".jsonl", ".parquet"))
    return directory / name.replace(".jsonl", ".parquet")


def extract_responses(split: str, manifest: pd.DataFrame, directory: Path = BANK_DIR, stream=stream_jsonl) -> Path:
    """Keep the five bank models' answers to every manifest task in one split."""
    name = f"responses_{split}.jsonl"
    wanted = set(manifest.loc[manifest["split"] == split, "task_id"])
    directory.mkdir(parents=True, exist_ok=True)
    rows = [{"task_id": r["task_id"], "family": r["dataset"], "model_id": r["model_id"], "text": r.get("text"),
             "finish_reason": r.get("finish_reason")}
            for r in stream(BASE_URL + name, FILES[name]["sha256"], FILES[name]["size"]) if r["task_id"] in wanted]
    pairs = {(r["task_id"], r["model_id"]) for r in rows}
    models = {m for _, m in pairs}
    absent = sorted({(t, m) for t in wanted for m in models} - pairs)
    # The bank has no response record for six of its scored cells. It scores them 0, so they stay as rows
    # without text. More than that would mean a broken file.
    if len(pairs) != len(rows) or len(models) != 5 or len(absent) > 6:
        raise BankError(f"{name}: {len(rows)} responses from {len(models)} models for {len(wanted)} tasks, "
                        f"{len(absent)} missing")
    if absent:
        print(f"  no response record for {absent}")
    family = dict(zip(manifest["task_id"], manifest["family"], strict=True))
    rows += [{"task_id": t, "family": family[t], "model_id": m, "text": None, "finish_reason": None} for t, m in absent]
    _write_parquet(rows, directory / name.replace(".jsonl", ".parquet"))
    return directory / name.replace(".jsonl", ".parquet")


def load_bank(kind: str, split: str | None = None, directory: Path = BANK_DIR) -> pd.DataFrame:
    """`kind` is tasks or responses. Both splits unless one is named. A missing text is None, not NaN."""
    table = pd.concat([pd.read_parquet(directory / f"{kind}_{s}.parquet").assign(split=s)
                       for s in ([split] if split else SPLITS)], ignore_index=True)
    return table.astype(object).where(table.notna(), None)
