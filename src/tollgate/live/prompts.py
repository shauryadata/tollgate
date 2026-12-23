"""What a task is asked with: the bank's own prompt, or a wording of this project.

The bank's MMLU-Pro prompt shows five worked examples and asks the model to think step by step. Anthropic's safeguards
began to refuse it on Dec 23, 2026, because it asks a model to write out its reasoning. This project needs only the
answer, so its own wording asks for one line and keeps the question exactly as it stands in the bank's prompt.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from tollgate.live.config import BANK, MMLU_IN_USE, PROMPTS_FILE, Config

START, END = "\n\nQuestion:\n", "\nAnswer: Let's think step by step."
COLUMNS = ["task_id", "prompt", "prompt_sha256"]


class PromptError(RuntimeError):
    """A prompt is not the one whose hash was committed."""


def question_of(prompt: str) -> str:
    """The question and its options, character for character, from the end of the bank's MMLU-Pro prompt.

    The marks include the line breaks around them, because one question has the word "Question:" in its own text.
    """
    before, start, last = prompt.rpartition(START)
    question, end, after = last.rpartition(END)
    if not (before and start and end) or after:
        raise PromptError("this does not end like an MMLU-Pro prompt of the bank")
    return "Question:\n" + question


def fill(template: str, category: str, prompt: str) -> str:
    """The question goes in last, so that nothing in its text can be taken for a place to fill."""
    return template.replace("{category}", category).replace("{question}", question_of(prompt))


def build(config: Config, manifest: pd.DataFrame, bank: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """Every wording of every task in use. MMLU-Pro tasks beyond the first 1,500 of a split are not built."""
    out = {BANK: dict(bank)}
    for name, wording in config.prompts.items():
        tasks = manifest[(manifest["family"] == wording.family) & (manifest["order"] < MMLU_IN_USE)]
        out[name] = {t: fill(wording.template, s, bank[t]) for t, s in zip(tasks["task_id"], tasks["subset"],
                                                                         strict=True)}
    return out


def hashes(built: Mapping[str, Mapping[str, str]]) -> pd.DataFrame:
    """One row per prompt of our own. The bank's prompts have their hashes in the manifest."""
    ours = [(t, name, text) for name, texts in built.items() if name != BANK for t, text in texts.items()]
    return pd.DataFrame([(t, name, hashlib.sha256(text.encode()).hexdigest()) for t, name, text in ours],
                        columns=COLUMNS)


def committed(built: dict[str, dict[str, str]], file: Path = PROMPTS_FILE) -> dict[str, dict[str, str]]:
    """The same prompts, once each of them has the hash that was committed before the first request."""
    if not file.exists() or not hashes(built).equals(pd.read_csv(file, dtype=str)):
        raise PromptError(f"the built prompts are not the ones in {file.name}")
    return built
