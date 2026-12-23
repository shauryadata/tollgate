"""Turn (run, arm, task, sample) into a request, and price a group of requests before sending it."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from statistics import mean

import pandas as pd

from tollgate.live.config import BANK, Arm, Config
from tollgate.live.costs import billed_usd


@dataclass(frozen=True)
class Spec:
    """One wanted answer. `custom_id` names it everywhere: in the batch, the raw files, and the tables."""

    run: str
    arm: str
    family: str
    task_id: str
    task_index: int
    sample_index: int
    block: int = 1
    prompt: str = BANK  # the wording

    @property
    def custom_id(self) -> str:
        return f"{self.run}-{self.arm}-{self.task_index:06d}-s{self.sample_index}"

    @property
    def question(self) -> tuple:
        """What is asked, whatever the run. Two runs that ask the same thing would pay for it twice."""
        return self.arm, self.task_id, self.sample_index, self.prompt


def first_of_each_subset(tasks: pd.DataFrame, counts: dict[str, int]) -> pd.DataFrame:
    rows = [tasks[tasks["subset"] == subset].head(n) for subset, n in counts.items()]
    return pd.concat(rows).sort_values("order")


def run_specs(config: Config, run: str, manifest: pd.DataFrame) -> list[Spec]:
    """Every answer a run wants, block by block: its range of tasks of each family, on each of its arms."""
    spec = config.runs[run]
    tasks = manifest[manifest["split"] == spec.split].sort_values("order")
    of_family = {family: rows for family, rows in tasks.groupby("family")}
    if spec.pick:
        of_family = {f: first_of_each_subset(of_family[f], counts) for f, counts in spec.pick.items()}
    bought = {s.question for s in run_specs(config, spec.answered_in, manifest)} if spec.answered_in else set()
    out = []
    for number, block in enumerate(config.blocks(run), 1):
        for family, (start, stop) in block.ranges.items():
            have = len(of_family.get(family, ()))
            if have < stop:
                raise ValueError(f"run {run} wants {stop} {family} tasks, the manifest has {have}")
            rows, prompt = of_family[family].iloc[start:stop], config.prompt_of(run, family)
            out += [Spec(run, arm, family, task, int(index), block.sample_index, number, prompt)
                    for arm in spec.only.get(family, spec.arms)
                    for task, index in zip(rows["task_id"], rows["task_index"], strict=True)]
    return [s for s in out if s.question not in bought]


def request_params(config: Config, arm: Arm, family: str, prompt: str) -> dict:
    """The prompt, unchanged, as one user message. Nothing else, so arms differ only in model and effort."""
    params = {
        "model": arm.model,
        "max_tokens": config.max_tokens[family],
        "messages": [{"role": "user", "content": prompt}],
        "output_config": {"effort": arm.effort},
    }
    if arm.thinking == "disabled":
        params["thinking"] = {"type": "disabled"}
    if family in config.formats:
        params["output_config"]["format"] = config.formats[family]
    return params


def request_row(config: Config, spec: Spec, prompt: str, attempt: int) -> dict:
    """What is stored about a request. The prompt itself is never copied, only named and matched by its hash."""
    arm = config.arms[spec.arm]
    params = request_params(config, arm, spec.family, prompt)
    return {
        "custom_id": spec.custom_id, "attempt": attempt, "run": spec.run, "arm": spec.arm, "family": spec.family,
        "task_id": spec.task_id, "task_index": spec.task_index, "sample_index": spec.sample_index,
        "prompt": spec.prompt, "model": arm.model, "thinking": arm.thinking, "effort": arm.effort,
        "max_tokens": params["max_tokens"],
        "prompt_chars": len(prompt), "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "request_sha256": hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest(),
        "api_version": config.api["version"],
    }


@dataclass(frozen=True)
class Projection:
    """What a group of requests should cost, and the most it could cost."""

    requests: int
    usd: float
    worst_usd: float
    input_tokens: float
    output_tokens: float
    basis: str


class Projector:
    """Projects billed cost from measured data where there is any, and from the config's guesses where not.

    `tokens_per_char` maps (arm, family) to input tokens per prompt character, from `count_tokens`.
    `measured_output` maps (arm, family) to the output token counts of its responses so far.
    `multiplier` is the safety factor on a measured mean. The default is the one in live.toml.
    """

    def __init__(self, config: Config, tokens_per_char: dict | None = None, measured_output: dict | None = None,
                 multiplier: float | None = None):
        self.config = config
        self.tokens_per_char = tokens_per_char or {}
        self.measured_output = measured_output or {}
        self.multiplier = config.caps["measured_multiplier"] if multiplier is None else multiplier

    def output_tokens(self, arm: str, family: str) -> tuple[float, str]:
        seen = self.measured_output.get((arm, family))
        if seen:
            expected = min(mean(seen) * self.multiplier, self.config.max_tokens[family])
            return expected, f"measured mean of {len(seen)} x {self.multiplier}"
        return float(self.config.arms[arm].guess_output_tokens[family]), "guess"

    def project(self, arm: str, family: str, prompt_chars: list[int], *, batch: bool) -> Projection:
        model = self.config.arms[arm].model
        per_char = self.tokens_per_char.get((arm, family), 1 / self.config.input_tokens["chars_per_token_guess"])
        expected, basis = self.output_tokens(arm, family)
        margin, ceiling = self.config.input_tokens["worst_case_margin"], self.config.max_tokens[family]
        inputs = [chars * per_char for chars in prompt_chars]
        return Projection(
            requests=len(inputs), basis=basis, output_tokens=expected,
            input_tokens=sum(inputs) / len(inputs) if inputs else 0.0,
            usd=sum(billed_usd(self.config, model, i, expected, batch=batch) for i in inputs),
            worst_usd=sum(billed_usd(self.config, model, i * margin, ceiling, batch=batch) for i in inputs),
        )
