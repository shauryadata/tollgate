"""Free checks against the live API, made before the first request that costs money.

They answer three questions. Does each model accept what its arm asks for? How many tokens are our prompts?
Has anything changed since the facts in live.toml were checked against the documentation?
"""

from __future__ import annotations

import json
import os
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
                         (fact["max_tokens"] >= max(config.max_tokens.values()), "this output limit")):
            if not ok:
                problems.append(f"{arm.id}: {arm.model} does not support {what}")
    return facts, problems


def count_prompts(config: Config, api: Api, manifest: pd.DataFrame, prompts: dict[str, str]) -> list[dict]:
    """Input tokens of the first few calibration prompts of each family, per arm. An estimate, says the API."""
    rows = []
    cal = manifest[manifest["split"] == "cal"]
    for family in config.families:
        tasks = cal[cal["family"] == family].sort_values("order")["task_id"]
        for arm in config.arms.values():
            for task_id in tasks.head(config.input_tokens["sample_prompts_per_family"]):
                tokens = api.count_tokens(request_params(config, arm, family, prompts[task_id]))
                rows.append({"arm": arm.id, "family": family, "task_id": task_id, "tokens": tokens,
                             "chars": len(prompts[task_id])})
    return rows


def preflight(config: Config, api: Api, manifest: pd.DataFrame, prompts: dict[str, str],
              file: Path = PREFLIGHT_FILE) -> dict:
    models, problems = check_models(config, api)
    counts = count_prompts(config, api, manifest, prompts) if not problems else []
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
    """Money may be spent only after a clean preflight that covers every arm and family in use."""
    if report is None:
        return "run `python -m tollgate.live preflight` first (it is free)"
    if report["problems"]:
        return "the last preflight found problems: " + "; ".join(report["problems"])
    missing = {(a, f) for a in config.arms for f in config.families} - set(tokens_per_char(report))
    if missing or report["api_version"] != config.api["version"]:
        return "live.toml changed since the last preflight, run it again"
    return None
