"""Free checks against the live API, made before the first request that costs money.

They answer three questions. Does each model accept what its arm asks for? How many tokens are our prompts?
Has anything changed since the facts in live.toml were checked against the documentation?
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from tollgate.live.api import Api
from tollgate.live.build import request_params
from tollgate.live.config import LIVE_DATA, Config

PREFLIGHT_FILE = LIVE_DATA / "preflight.json"


def check_models(config: Config, api: Api) -> tuple[dict, list[str]]:
    """What the Models API says about each model, and every way it contradicts an arm."""
    facts, problems = {}, []
    longest = max([*config.max_tokens.values(), *(r.max_tokens or 0 for r in config.runs.values())])
    for model in sorted({a.model for a in config.arms.values()}):
        info = api.model(model)
        capabilities = info["capabilities"]
        facts[model] = {
            "max_tokens": info["max_tokens"], "max_input_tokens": info["max_input_tokens"],
            "batch": capabilities["batch"]["supported"],
            "thinking": {k: v["supported"] for k, v in capabilities["thinking"]["types"].items()},
            "effort": {k: v["supported"] for k, v in capabilities["effort"].items() if isinstance(v, dict)},
        }
    for arm in config.arms.values():
        fact = facts[arm.model]
        for ok, what in ((fact["batch"], "batches"), (fact["thinking"].get(arm.thinking), f"{arm.thinking} thinking"),
                         (fact["effort"].get(arm.effort), f"effort {arm.effort}"),
                         (fact["max_tokens"] >= longest, "this output limit")):
            if not ok:
                problems.append(f"{arm.id}: {arm.model} does not support {what}")
    return facts, problems


def in_use(config: Config) -> list[tuple[str, str, str]]:
    """Every (arm, family, split) that some run of the active gate sends."""
    return sorted({(arm, family, run.split) for run in config.runs.values() if run.gate == config.caps["gate"]
                   for arm in run.arms for family in config.run_tasks(run.id)})


def count_prompts(config: Config, api: Api, manifest: pd.DataFrame, prompts: Mapping[str, str]) -> list[dict]:
    """Input tokens of the first few prompts of each family and split in use, per arm. An estimate, says the API."""
    rows = []
    for arm, family, split in in_use(config):
        tasks = manifest[(manifest["split"] == split) & (manifest["family"] == family)].sort_values("order")["task_id"]
        for task_id in tasks.head(config.input_tokens["sample_prompts_per_family"]):
            tokens = api.count_tokens(request_params(config, config.arms[arm], family, prompts[task_id]))
            rows.append({"arm": arm, "family": family, "split": split, "task_id": task_id, "tokens": tokens,
                         "chars": len(prompts[task_id])})
    return rows


def preflight(config: Config, api: Api, manifest: pd.DataFrame, prompts: Mapping[str, str],
              file: Path = PREFLIGHT_FILE, more: Iterable[tuple] = ()) -> dict:
    """`more` holds the (config, manifest, prompts) of runs that do not send the bank's prompts."""
    models, problems = check_models(config, api)
    counts = [] if problems else [row for sends in ((config, manifest, prompts), *more)
                                  for row in count_prompts(sends[0], api, *sends[1:])]
    report = {"checked_at": datetime.now(UTC).isoformat(), "api_version": config.api["version"], "models": models,
              "problems": problems, "token_counts": counts}
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(file.name + ".part")
    part.write_text(json.dumps(report, indent=1))
    os.replace(part, file)
    return report


def tokens_per_char(report: dict | None) -> dict[tuple[str, str], float]:
    """Input tokens per prompt character for each (arm, family), from a preflight report."""
    if not report or not report["token_counts"]:
        return {}
    sums = pd.DataFrame(report["token_counts"]).groupby(["arm", "family"])[["tokens", "chars"]].sum()
    return (sums["tokens"] / sums["chars"]).to_dict()


def load_report(file: Path = PREFLIGHT_FILE) -> dict | None:
    return json.loads(file.read_text()) if file.exists() else None


def why_not_ready(config: Config, report: dict | None) -> str | None:
    """Money may be spent only after a clean preflight that covers every arm, family, and split in use."""
    if report is None:
        return "run `python -m tollgate.live preflight` first (it is free)"
    if report["problems"]:
        return "the last preflight found problems: " + "; ".join(report["problems"])
    missing = set(in_use(config)) - {(c["arm"], c["family"], c.get("split", "cal")) for c in report["token_counts"]}
    if missing or report["api_version"] != config.api["version"]:
        return "the last preflight does not cover everything that this would send, run it again"
    return None
