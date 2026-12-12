"""LLM Routing Response Bank (Hugging Face `Lurume/llm-routing-response-bank`).

Five 2026 models answer 13,059 evaluation tasks and 256 calibration tasks from four
benchmark families. Quality is binary. GPQA rows carry no prompt text by design.
Terms: ODC-BY-4.0 with attribution to the dataset repository, plus per-family notices.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.data.download import fetch_file, stream_jsonl
from tollgate.paths import PROCESSED, RAW

BASE_URL = "https://huggingface.co/datasets/Lurume/llm-routing-response-bank/resolve/main/"
DATASET_COMMIT = "547beb31ecd8f12b116b87eb4f56feee73edda6c"
FILES = {
    "scores_cal.jsonl": {"size": 349_266, "git_sha1": "3c6fdeceef3466bb0a0cd017c98ef3dfcbdc7852"},
    "scores_eval.jsonl": {"size": 12_952_125,
                          "sha256": "09b7376e7964a85aee77644af64188b8b14156fab6201e6f3e80852ea6e42b4b"},
    "responses_cal.jsonl": {"size": 62_806_440,
                            "sha256": "31262ff3c39cf66c17332bdc3f104bdf25c4abedd8dc75767297fa67c2a08de5"},
    "responses_eval.jsonl": {"size": 942_083_749,
                             "sha256": "c0b9df2c194730cd24757001878a1e24648b4990747d60157261b60818e42305"},
    "tasks_cal.jsonl": {"size": 414_668_199,
                        "sha256": "f1edbe1159b3dc827f68d8363d1f75e12f33797db977cde045bd1e7127575cbe"},
    "tasks_eval.jsonl": {"size": 4_135_614_754,
                         "sha256": "14fc948d19d5287cea1cfab02d7059949f6fd12c4262ede526b2fc2c3785be2c"},
}
SPLITS = ("cal", "eval")
REFERENCE = "deepseek-v4-pro"
PROMPT_HEAD_CHARS = 1500
RAW_DIR = RAW / "response_bank"


def reduce_response(d: dict) -> dict:
    u = d.get("usage") or {}
    return {
        "task_id": d.get("task_id"), "family": d.get("dataset"), "model_id": d.get("model_id"),
        "cost_usd": d.get("official_usd"), "input_tokens": u.get("input"), "output_tokens": u.get("output"),
        "reasoning_tokens": u.get("reasoning_tokens"), "cache_read_tokens": u.get("cache_read"),
        "finish_reason": d.get("finish_reason"), "has_text": d.get("text") is not None,
    }


def reduce_task(d: dict) -> dict:
    p = d.get("prompt")
    return {
        "task_id": d.get("task_id"), "family": d.get("dataset"), "subset": d.get("subset"),
        "category": d.get("category"),
        "prompt_chars": d.get("prompt_chars", len(p) if p else None),
        "prompt_head": p[:PROMPT_HEAD_CHARS] if p else None, "prompt_sha256": d.get("prompt_sha256"),
    }


def processed_path(kind: str, split: str) -> Path:
    return PROCESSED / f"bank_{kind}_{split}.parquet"


def build_scores(split: str) -> Path:
    name = f"scores_{split}.jsonl"
    raw = fetch_file(BASE_URL + name, RAW_DIR / name, **FILES[name])
    df = pd.read_json(raw, lines=True).rename(columns={"dataset": "family"})
    out = processed_path("scores", split)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return out


def build_streamed(kind: str, split: str) -> Path:
    """Stream responses or tasks, keep only the small fields, write Parquet once the hash checks out."""
    name = f"{kind}_{split}.jsonl"
    reduce = reduce_response if kind == "responses" else reduce_task
    rows = [reduce(d) for d in stream_jsonl(BASE_URL + name, FILES[name]["sha256"], FILES[name]["size"])]
    out = processed_path(kind, split)
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(out, index=False)
    return out


@dataclass
class BankData:
    """Quality and cost matrices with one row per task (sorted by task id) and one column per model."""

    Q: np.ndarray
    C: np.ndarray
    models: list[str]
    task_id: np.ndarray
    family: np.ndarray
    category: np.ndarray
    subset: np.ndarray
    prompt: np.ndarray
    cost_filled: np.ndarray  # True where the cost was missing and filled

    @property
    def reference(self) -> int:
        return self.models.index(REFERENCE)


def load(split: str = "eval") -> BankData:
    """Join scores to costs the same way as the feasibility run (verify_bank2.py)."""
    s = pd.read_parquet(processed_path("scores", split))
    r = pd.read_parquet(processed_path("responses", split))
    t = pd.read_parquet(processed_path("tasks", split))
    if s.duplicated(["task_id", "model_id"]).any() or r.duplicated(["task_id", "model_id"]).any():
        raise ValueError("duplicate (task, model) keys in the response bank")
    m = s.merge(r[["task_id", "model_id", "cost_usd"]], on=["task_id", "model_id"], how="left")
    missing = m["cost_usd"].isna().to_numpy()
    # A few refusal cells have no billing record. They are scored 0, so give them the
    # model's mean cost within the family rather than a free answer.
    m["cost_usd"] = m["cost_usd"].fillna(m.groupby(["family", "model_id"])["cost_usd"].transform("mean"))
    m["cost_filled"] = missing
    tasks = np.sort(m["task_id"].unique())
    models = sorted(m["model_id"].unique())
    piv = lambda col: m.pivot(index="task_id", columns="model_id", values=col).loc[tasks, models]  # noqa: E731
    first = m.drop_duplicates("task_id").set_index("task_id").loc[tasks]
    tt = t.set_index("task_id").reindex(tasks)
    return BankData(
        Q=piv("quality").to_numpy(float), C=piv("cost_usd").to_numpy(float), models=list(models),
        task_id=np.asarray(tasks, dtype=str), family=first["family"].to_numpy(str),
        category=tt["category"].fillna("none").to_numpy(str), subset=tt["subset"].fillna("none").to_numpy(str),
        prompt=tt["prompt_head"].fillna("").to_numpy(dtype=object), cost_filled=piv("cost_filled").to_numpy(bool),
    )
