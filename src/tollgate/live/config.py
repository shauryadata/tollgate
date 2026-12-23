"""Arms, limits, prices, runs, and caps, read from configs/live.toml."""

from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from tollgate.paths import DATA, FIGURES, RESULTS, ROOT

CONFIG_FILE = ROOT / "configs" / "live.toml"
MANIFEST_FILE = ROOT / "configs" / "live_manifest.csv"
FLAGS_FILE = ROOT / "configs" / "live_flags.csv"
PROMPTS_FILE = ROOT / "configs" / "live_prompts.csv"
LIVE_DATA = DATA / "live"
LIVE_RESULTS = RESULTS / "live"
LIVE_FIGURES = FIGURES / "live"

FAMILIES = ("mmlu_pro", "livecodebench")
MMLU_IN_USE = 1500  # evaluation tasks of MMLU-Pro that Gate 2B uses, the first ones of the manifest
EFFORTS = ("low", "medium", "high", "xhigh", "max")
MODES = ("sync", "stream", "batch")
BANK = "bank"  # the wording of a task that is sent with the bank's own prompt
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
    retired: date | None = None  # since then nothing is sent to it. Its answers stay


@dataclass(frozen=True)
class Wording:
    """This project's own prompt for the tasks of one family. `prompts.build` fills the template."""

    family: str
    template: str


@dataclass(frozen=True)
class RunSpec:
    """A run asks each of its arms the first N tasks of each family, in the fixed order of the manifest."""

    id: str
    gate: str  # the gate that pays for it, from its own cap
    purpose: str
    mode: str
    arms: tuple[str, ...]
    sample_index: int
    tasks: dict[str, int]
    tasks_without_code: dict[str, int] | None = None
    split: str = "cal"
    closed: date | None = None  # since then nothing is sent for it. Its answers stay
    prompt: dict[str, str] = field(default_factory=dict)  # the wording per family, where it is not the bank's prompt
    only: dict[str, list[str]] = field(default_factory=dict)  # families that only some of the arms answer
    pick: dict[str, dict[str, int]] | None = None  # the first tasks of each subset, instead of the first of the family
    answered_in: str | None = None  # what this run answered to the same prompt counts, and is not bought again
    block: dict[str, int] | None = None  # tasks of each family in one block. A block ends before the next one starts
    repeat: dict[str, int] | None = None  # asked once more, as the next sample, after everything else has ended
    cut_off_in: tuple[str, ...] = ()  # has no tasks of its own: it asks again what these runs left cut off
    max_tokens: int | None = None  # takes the place of the family's limit
    guess_output_tokens: int | None = None  # for a run with its own limit
    stops_at_cap: bool = False  # goes as far as the cap allows, instead of not starting
    first_chunks_alone: bool = False  # the first chunk of each arm and family goes while nothing else is out


@dataclass(frozen=True)
class Block:
    """Requests that go out together: a sample index, and a range of the manifest's order in each family."""

    sample_index: int
    ranges: dict[str, tuple[int, int]]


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
    prompts: dict[str, Wording] = field(default_factory=dict)
    never_again: dict[str, str] = field(default_factory=dict)  # per family, the wording that no run may send any more

    @property
    def families(self) -> tuple[str, ...]:
        return FAMILIES if self.code_family["enabled"] else ("mmlu_pro",)

    def cap(self, gate: str) -> float:
        return self.caps["usd"] if gate == self.caps["gate"] else self.caps["finished"][gate]

    @property
    def gates(self) -> list[str]:
        return [*self.caps["finished"], self.caps["gate"]]

    @property
    def open_runs(self) -> list[RunSpec]:
        """The runs of the active gate that may still send something."""
        return [r for r in self.runs.values() if r.gate == self.caps["gate"] and r.closed is None]

    def prompt_of(self, run: str, family: str) -> str:
        """Which wording a run sends. Answers to different wordings are never pooled."""
        return self.runs[run].prompt.get(family, BANK)

    def forbidden(self, arm: str, family: str, prompt: str) -> str | None:
        """Why this may never be sent again, or None."""
        if self.arms[arm].retired:
            return f"{arm} is retired and gets nothing more"
        if self.never_again.get(family) == prompt:
            return f"the {prompt} prompt of {family} is never sent again"
        return None

    def run_tasks(self, run: str) -> dict[str, int]:
        """How many tasks of each family a run takes from its split."""
        spec = self.runs[run]
        if not self.code_family["enabled"] and spec.tasks_without_code is not None:
            return dict(spec.tasks_without_code)
        return {f: n for f, n in spec.tasks.items() if f not in FAMILIES or f in self.families}

    def blocks(self, run: str) -> list[Block]:
        """What a run sends, in order. Most runs have one block. The last block takes what is left."""
        spec, tasks = self.runs[run], self.run_tasks(run)
        size = spec.block or tasks
        count = max((math.ceil(n / size[f]) for f, n in tasks.items()), default=0)
        out = [Block(spec.sample_index, {f: (k * size[f], min((k + 1) * size[f], n)) for f, n in tasks.items()
                                         if k * size[f] < n}) for k in range(count)]
        if spec.repeat:
            out.append(Block(spec.sample_index + 1, {f: (0, n) for f, n in spec.repeat.items() if f in self.families}))
        return out

    def for_run(self, run: str) -> Config:
        """The settings a run is sent and priced with. Only a run with its own token limit differs."""
        spec = self.runs.get(run)
        if spec is None or spec.max_tokens is None:
            return self
        guess = dict.fromkeys(self.max_tokens, spec.guess_output_tokens)
        return replace(self, max_tokens=dict.fromkeys(self.max_tokens, spec.max_tokens),
                       arms={k: replace(a, guess_output_tokens=guess) for k, a in self.arms.items()})


def load_config(file: Path = CONFIG_FILE) -> Config:
    raw = tomllib.loads(Path(file).read_text())
    prices = {model: Price(**p) for model, p in raw["prices"].pop("models").items()}
    batch_multiplier = raw["prices"].pop("batch_multiplier")
    arms = {a["id"]: Arm(**a) for a in raw["arms"]}
    runs = {name: RunSpec(id=name, **{**r, "arms": tuple(r["arms"]), "cut_off_in": tuple(r.get("cut_off_in", ()))})
            for name, r in raw["runs"].items()}
    if len(arms) != len(raw["arms"]):
        raise ConfigError("two arms share an id")
    config = Config(api=raw["api"], caps=raw["caps"], code_family=raw["code_family"], batch=raw["batch"],
                    max_tokens=raw["max_tokens"], input_tokens=raw["input_tokens"], prices=prices,
                    price_source=raw["prices"], batch_multiplier=batch_multiplier, arms=arms, runs=runs,
                    judge=raw["judge"], prompts={k: Wording(**p) for k, p in raw["prompts"].items()},
                    never_again=raw["never_again"])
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
        if not set(run.tasks) | set(run.tasks_without_code or {}) <= set(config.max_tokens):
            raise ConfigError(f"run {run.id}: unknown task family")
        if run.gate not in config.gates or run.split not in ("cal", "eval"):
            raise ConfigError(f"run {run.id}: unknown gate or split")
        if run.block and set(run.block) != set(run.tasks):
            raise ConfigError(f"run {run.id}: a block needs a size for each family of the run")
        if (run.cut_off_in or run.max_tokens is not None) and not (
                run.cut_off_in and set(run.cut_off_in) <= set(config.runs) and run.max_tokens
                and run.guess_output_tokens):
            raise ConfigError(f"run {run.id}: asking again needs known runs, a limit, and a guess")
        for family, prompt in run.prompt.items():
            if prompt not in config.prompts or config.prompts[prompt].family != family:
                raise ConfigError(f"run {run.id}: no wording {prompt} for {family}")
        if not all(set(some) <= set(run.arms) for some in run.only.values()):
            raise ConfigError(f"run {run.id}: `only` names an arm that the run does not have")
        if run.pick and {f: sum(n.values()) for f, n in run.pick.items()} != run.tasks:
            raise ConfigError(f"run {run.id}: the picked tasks do not add up")
        if run.answered_in is not None and run.answered_in not in config.runs:
            raise ConfigError(f"run {run.id}: answers from an unknown run")
        if run.mode == "sync" and max(config.max_tokens.values()) > MAX_NONSTREAMING_TOKENS:
            raise ConfigError(f"run {run.id}: max_tokens is too long for a request that is not streamed")
    for run in config.open_runs:
        for family in FAMILIES if run.cut_off_in else run.tasks:
            for arm in run.only.get(family, run.arms):
                if why := config.forbidden(arm, family, config.prompt_of(run.id, family)):
                    raise ConfigError(f"run {run.id}: {why}")
    if config.caps["gate"] in config.caps["finished"]:
        raise ConfigError("the active gate cannot be a finished one")
    if config.judge["arm"] not in config.arms or not set(config.judge["from_runs"]) <= set(config.runs):
        raise ConfigError("judge: unknown arm or run")
    if not 1 <= config.batch["first_chunk"] <= config.batch["max_requests_per_chunk"] <= 250:
        raise ConfigError("chunks hold between 1 and 250 requests, and the first one is not the largest")
