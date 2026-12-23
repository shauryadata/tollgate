"""Arms, limits, prices, runs, and caps, read from configs/live.toml."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from tollgate.paths import DATA, FIGURES, RESULTS, ROOT

CONFIG_FILE = ROOT / "configs" / "live.toml"
MANIFEST_FILE = ROOT / "configs" / "live_manifest.csv"
FLAGS_FILE = ROOT / "configs" / "live_flags.csv"
LIVE_DATA = DATA / "live"
LIVE_RESULTS = RESULTS / "live"
LIVE_FIGURES = FIGURES / "live"

FAMILIES = ("mmlu_pro", "livecodebench")
MMLU_IN_USE = 1500  # evaluation tasks of MMLU-Pro that Gate 2B uses, the first ones of the manifest
EFFORTS = ("low", "medium", "high", "xhigh", "max")
MODES = ("sync", "stream", "batch")
# The Python SDK refuses a longer request that is not streamed.
MAX_NONSTREAMING_TOKENS = 21_333


class ConfigError(ValueError):
    """configs/live.toml asks for something the API or the harness would reject."""


@dataclass(frozen=True)
class Price:
    """USD per million tokens at standard (not batch) rates."""

    input: float
    output: float
    max_prompt_tokens: int | None = None


@dataclass(frozen=True)
class Arm:
    """One option for the router: a model at one effort level, with thinking on or off."""

    id: str
    model: str
    thinking: str
    effort: str
    full_coverage: bool
    guess_output_tokens: dict[str, int]


@dataclass(frozen=True)
class RunSpec:
    id: str
    purpose: str
    mode: str
    arms: tuple[str, ...]
    sample_index: int
    tasks: dict[str, int]
    tasks_without_code: dict[str, int]
    stops_at_cap: bool = False  # goes as far as the cap allows, instead of not starting


@dataclass(frozen=True)
class Config:
    api: dict
    caps: dict
    code_family: dict
    batch: dict
    max_tokens: dict[str, int]
    input_tokens: dict
    prices: dict[str, Price]
    price_source: dict
    batch_multiplier: float
    arms: dict[str, Arm]
    runs: dict[str, RunSpec]
    judge: dict
    formats: dict[str, dict] = field(default_factory=dict)  # families whose answers must be JSON

    @property
    def families(self) -> tuple[str, ...]:
        return FAMILIES if self.code_family["enabled"] else ("mmlu_pro",)

    def run_tasks(self, run: str) -> dict[str, int]:
        """How many calibration tasks of each family a run takes."""
        spec = self.runs[run]
        return dict(spec.tasks if self.code_family["enabled"] else spec.tasks_without_code)


def load_config(file: Path = CONFIG_FILE) -> Config:
    raw = tomllib.loads(Path(file).read_text())
    prices = {model: Price(**p) for model, p in raw["prices"].pop("models").items()}
    batch_multiplier = raw["prices"].pop("batch_multiplier")
    arms = {a["id"]: Arm(**a) for a in raw["arms"]}
    runs = {name: RunSpec(id=name, **{**r, "arms": tuple(r["arms"])}) for name, r in raw["runs"].items()}
    if len(arms) != len(raw["arms"]):
        raise ConfigError("two arms share an id")
    config = Config(api=raw["api"], caps=raw["caps"], code_family=raw["code_family"], batch=raw["batch"],
                    max_tokens=raw["max_tokens"], input_tokens=raw["input_tokens"], prices=prices,
                    price_source=raw["prices"], batch_multiplier=batch_multiplier, arms=arms, runs=runs,
                    judge=raw["judge"])
    _validate(config)
    return config


def _validate(config: Config) -> None:
    for arm in config.arms.values():
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", arm.id):
            raise ConfigError(f"arm id {arm.id!r} cannot go into a custom_id")
        if arm.model not in config.prices:
            raise ConfigError(f"{arm.id}: no price for {arm.model}")
        if arm.effort not in EFFORTS or arm.thinking not in ("adaptive", "disabled"):
            raise ConfigError(f"{arm.id}: unknown effort or thinking setting")
        if arm.thinking == "disabled" and arm.effort in ("xhigh", "max"):
            raise ConfigError(f"{arm.id}: the API rejects disabled thinking above effort high")
    for run in config.runs.values():
        if run.mode not in MODES or not set(run.arms) <= set(config.arms):
            raise ConfigError(f"run {run.id}: unknown mode or arm")
        if not set(run.tasks) | set(run.tasks_without_code) <= set(config.max_tokens):
            raise ConfigError(f"run {run.id}: unknown task family")
        if run.mode == "sync" and max(config.max_tokens.values()) > MAX_NONSTREAMING_TOKENS:
            raise ConfigError(f"run {run.id}: max_tokens is too long for a request that is not streamed")
    if config.judge["arm"] not in config.arms or not set(config.judge["from_runs"]) <= set(config.runs):
        raise ConfigError("judge: unknown arm or run")
    if not 1 <= config.batch["max_requests_per_chunk"] <= 250:
        raise ConfigError("chunks hold between 1 and 250 requests")
