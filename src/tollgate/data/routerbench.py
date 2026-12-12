"""RouterBench 0-shot (Hugging Face `withmartian/routerbench`, Hu et al. 2024, arXiv:2403.12031).

36,497 prompts from 86 task types, each answered by 11 models from 2023, with a
quality score in [0, 1] and the cost in dollars. The dataset card states no license,
so the file is never redistributed. It is fetched from Hugging Face, loaded once
through the restricted unpickler, and kept as Parquet.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.data.download import fetch_file
from tollgate.data.safe_pickle import safe_load
from tollgate.paths import PROCESSED, RAW

URL = "https://huggingface.co/datasets/withmartian/routerbench/resolve/main/routerbench_0shot.pkl"
SHA256 = "ba4f77f19517610a707c374e99322d7750c30fc4ae7ff5527888595a1e65d36d"
SIZE = 99_567_659
DATASET_COMMIT = "784021482c3f320c6619ed4b3bb3b41a21424fcb"
RAW_FILE = RAW / "routerbench" / "routerbench_0shot.pkl"
PARQUET = PROCESSED / "routerbench.parquet"

# Column order of the source file and of the feasibility run. np.argmax breaks exact
# ties toward the first column, so this order is part of the reproduction.
MODELS = [
    "WizardLM/WizardLM-13B-V1.2", "claude-instant-v1", "claude-v1", "claude-v2", "gpt-3.5-turbo-1106",
    "gpt-4-1106-preview", "meta/code-llama-instruct-34b-chat", "meta/llama-2-70b-chat",
    "mistralai/mistral-7b-chat", "mistralai/mixtral-8x7b-chat", "zero-one-ai/Yi-34B-Chat",
]
REFERENCE = "gpt-4-1106-preview"
EXPECTED_ROWS, EXPECTED_TASKS = 36_497, 86


def short_name(model: str) -> str:
    return model.split("/")[-1]


def build(raw_file: Path = RAW_FILE, out: Path = PARQUET) -> Path:
    fetch_file(URL, raw_file, sha256=SHA256, size=SIZE)
    df = safe_load(raw_file)
    if not isinstance(df, pd.DataFrame):
        raise TypeError(f"expected a DataFrame, got {type(df).__name__}")
    Q = df[MODELS].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    C = df[[m + "|total_cost" for m in MODELS]].to_numpy(float)
    if np.isnan(Q).any() or np.isnan(C).any():
        raise ValueError(f"missing values: {int(np.isnan(Q).sum())} quality, {int(np.isnan(C).sum())} cost")
    table = pd.DataFrame({
        "sample_id": df["sample_id"].astype(str).to_numpy(),
        "eval_name": df["eval_name"].astype(str).to_numpy(),
        "prompt": df["prompt"].map(str).to_numpy(),
    })
    for j, m in enumerate(MODELS):
        table[f"quality::{m}"] = Q[:, j]
    for j, m in enumerate(MODELS):
        table[f"cost::{m}"] = C[:, j]
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out, index=False)
    print(f"  {len(table)} rows, {len(MODELS)} models, {table['eval_name'].nunique()} task types")
    return out


@dataclass
class RouterBenchData:
    Q: np.ndarray
    C: np.ndarray
    models: list[str]
    eval_name: np.ndarray
    sample_id: np.ndarray
    prompt: np.ndarray

    @property
    def reference(self) -> int:
        return self.models.index(REFERENCE)

    @property
    def short(self) -> list[str]:
        return [short_name(m) for m in self.models]


def load(file: Path = PARQUET) -> RouterBenchData:
    t = pd.read_parquet(file)
    return RouterBenchData(
        Q=t[[f"quality::{m}" for m in MODELS]].to_numpy(float),
        C=t[[f"cost::{m}" for m in MODELS]].to_numpy(float),
        models=list(MODELS),
        eval_name=t["eval_name"].to_numpy(str),
        sample_id=t["sample_id"].to_numpy(str),
        prompt=t["prompt"].to_numpy(dtype=object),
    )
