"""Turn the committed pilot tables into the numbers of pilot.json and plan.json. Nothing here needs data/live."""

from __future__ import annotations

import math
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.live.config import LIVE_RESULTS, Config

QUALITY_RUN = {"p1": 0, "p3": 1}  # an arm's quality comes from p1, or from p3 for the arm that p1 leaves out
TABLES = ("pilot_scores", "pilot_spend", "pilot_plans", "pilot_bank")
SAFETY = 1.25
REPEAT_SHARE = 0.10
MMLU_SIZES, CODE_SIZES, BUDGETS = (1500, 2000, 3000, 4000), (0, 150, 300), (60, 100, 150)
CROWD = 3  # this many arms on one wrong letter make a crowd


def load_tables(folder: Path = LIVE_RESULTS) -> dict[str, pd.DataFrame]:
    return {name: pd.read_csv(folder / f"{name}.csv") for name in TABLES}


def wilson(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """The Wilson 95% interval for a share. Unlike the textbook interval it stays inside 0 and 1."""
    if n == 0:
        return math.nan, math.nan
    share, z2 = successes / n, z * z
    center = (share + z2 / (2 * n)) / (1 + z2 / n)
    half = z / (1 + z2 / n) * math.sqrt(share * (1 - share) / n + z2 / (4 * n * n))
    return max(0.0, center - half), min(1.0, center + half)


def share(successes: int, n: int) -> dict:
    low, high = wilson(successes, n)
    return {"count": int(successes), "of": int(n), "share": successes / n if n else math.nan, "low": low, "high": high}


def spread(values: pd.Series) -> dict:
    v = values.dropna().to_numpy(float)
    if not len(v):
        return {"n": 0, "mean": math.nan, "median": math.nan, "p95": math.nan, "max": math.nan}
    return {"n": len(v), "mean": v.mean(), "median": np.median(v), "p95": np.quantile(v, 0.95), "max": v.max()}


def quality_rows(scores: pd.DataFrame) -> pd.DataFrame:
    """The answers an arm's quality is read from: its first sample of each task, from a batch."""
    rows = scores[scores["run"].isin(QUALITY_RUN)]
    first = rows.assign(rank=rows["run"].map(QUALITY_RUN)).groupby("arm")["rank"].transform("min")
    return rows[rows["run"].map(QUALITY_RUN) == first]


def arm_row(rows: pd.DataFrame) -> dict:
    """Everything pilot.json says about one arm on one group of tasks."""
    n, answered = len(rows), rows[rows["status"] == "succeeded"]
    outcome = rows["outcome"].value_counts()
    attempts = int(rows["attempts"].sum())
    return {
        "tasks": n, "quality": share(int(rows["quality"].sum()), n),
        "input_tokens": spread(answered["input_tokens"]), "output_tokens": spread(answered["output_tokens"]),
        "thinking_tokens": spread(answered["thinking_tokens"]),
        "thought": share(int((answered["thinking_tokens"] > 0).sum()), len(answered)),
        "visible_tokens": spread(answered["output_tokens"] - answered["thinking_tokens"]),
        "list_cost_usd": spread(answered["list_cost_usd"]),
        "billed_cost_usd": spread(answered["billed_cost_usd"]),
        "truncated": share(int(outcome.get("truncated", 0)), n),
        "refused": share(int(outcome.get("refused", 0)), n),
        "unparsed": share(int(outcome.get("unparsed", 0)), n),
        "api_errors": share(attempts - len(answered), attempts),
    }


def groups(rows: pd.DataFrame, difficulty: pd.Series):
    """Each family as a whole, then LiveCodeBench by difficulty."""
    for family, g in rows.groupby("family", sort=False):
        yield family, "all", g
        if family == "livecodebench":
            level = g["task_id"].map(difficulty)
            for name in ("easy", "medium", "hard"):
                if (level == name).any():
                    yield family, name, g[level == name]


def on_the_same_tasks(rows: pd.DataFrame, arms: list[str], extra_arm: str) -> list[dict]:
    """Every arm on only the tasks the extra arm answered, so that it is compared on equal terms."""
    tasks = set(rows.loc[rows["arm"] == extra_arm, "task_id"])
    return [{"arm": arm, "family": family, **arm_row(g)}
            for arm in arms if tasks
            for family, g in rows[(rows["arm"] == arm) & rows["task_id"].isin(tasks)].groupby("family", sort=False)]


def noise(scores: pd.DataFrame, arms: list[str]) -> list[dict]:
    """How often the same arm, asked the same question twice, changes its letter or its correctness."""
    out = []
    keep = ["task_id", "quality", "parsed_answer"]
    for arm in arms:
        mine = scores[(scores["arm"] == arm) & (scores["family"] == "mmlu_pro")]
        first, second = (mine[mine["run"] == run][keep] for run in ("p1", "p2"))
        both = first.merge(second, on="task_id", suffixes=("_1", "_2"), validate="one_to_one")
        if both.empty:
            continue
        letters = both["parsed_answer_1"].fillna("none") != both["parsed_answer_2"].fillna("none")
        n = len(both)
        out.append({
            "arm": arm, "tasks": n,
            "correctness_changed": share(int((both["quality_1"] != both["quality_2"]).sum()), n),
            "letter_changed": share(int(letters.sum()), n), "quality_first": both["quality_1"].mean(),
            "quality_second": both["quality_2"].mean(),
        })
    return out


def shared_misses(scores: pd.DataFrame, bank: pd.DataFrame) -> dict:
    """The multiple-choice tasks the best arm misses, and how many other arms pick the very same wrong letter.

    That makes a task worth a look and proves nothing, because models share mistakes too. So this also counts the
    tasks where a crowd of arms agrees against the key while the best arm sides with it.
    """
    first = scores[(scores["run"] == "p1") & (scores["family"] == "mmlu_pro")]
    if first.empty:
        return {}
    best = first.groupby("arm")["quality"].mean().idxmax()
    letters = first.pivot(index="task_id", columns="arm", values="parsed_answer")
    missed = first.loc[(first["arm"] == best) & (first["quality"] == 0) & first["parsed_answer"].notna(), "task_id"]
    mine = letters.loc[missed, best]
    right = bank[bank["quality"] == 1].groupby("task_id").size()
    wrong = first[(first["quality"] == 0) & first["parsed_answer"].notna()]
    crowds = wrong.groupby(["task_id", "parsed_answer"])["arm"].agg(set)
    crowds = crowds[crowds.map(len) >= CROWD]
    return {"arm": best, "missed": len(missed),
            "same_letter": {arm: int((letters.loc[missed, arm] == mine).sum()) for arm in letters if arm != best},
            "crowd_against_the_key": {"arms_at_least": CROWD, "tasks": len(crowds),
                                      "with_the_best_arm": int(crowds.map(lambda arms: best in arms).sum())},
            "tasks": [{"task_id": t, "bank_models_right": int(right.get(t, 0))} for t in missed]}


def latency(scores: pd.DataFrame, arms: list[str]) -> list[dict]:
    rows = scores[(scores["run"] == "p4") & (scores["status"] == "succeeded")]
    out = []
    for arm in arms:
        for family, g in rows[rows["arm"] == arm].groupby("family", sort=False):
            out.append({
                "arm": arm, "family": family, "requests": len(g), "first_text_seconds": spread(g["first_text_seconds"]),
                "total_seconds": spread(g["total_seconds"]),
                "output_tokens_per_second": spread(g["output_tokens"] / g["total_seconds"]),
                "no_visible_text": int(g["first_text_seconds"].isna().sum()),
            })
    return out


def bank_rows(bank: pd.DataFrame, difficulty: pd.Series) -> list[dict]:
    return [{"model_id": model, "family": family, "difficulty": level, "tasks": len(g),
             "quality": share(int(g["quality"].sum()), len(g)), "cost_usd": spread(g["cost_usd"]),
             "output_tokens": spread(g["output_tokens"])}
            for model, rows in bank.groupby("model_id") for family, level, g in groups(rows, difficulty)]


def spend_summary(tables: dict[str, pd.DataFrame], cap: float) -> dict:
    spend, plans = tables["pilot_spend"], tables["pilot_plans"]
    runs = [{"run": run, "requests": int(g["requests"].sum()),
             "projected_before_usd": float(plans.loc[plans["run"] == run, "usd"].sum()),
             "projected_when_sent_usd": float(g["projected_usd"].sum()), "billed_usd": float(g["billed_usd"].sum())}
            for run, g in spend.groupby("run", sort=False)]
    total = {k: sum(r[k] for r in runs) for k in runs[0] if k != "run"} if runs else {}
    return {"cap_usd": cap, "runs": runs, "total": total, "chunks_not_settled": int(spend["billed_usd"].isna().sum())}


CAVEATS = [
    "The bank's cost is what its provider billed in September 2026, at reasoning effort high, with cache discounts.",
    "Our cost is list price from token counts, with no caching, in December 2026.",
    "Both sets of models saw the same prompts and are graded by the same rules.",
    "At most 128 multiple-choice and 88 coding tasks. The intervals are wide. No routing gain is computed from them.",
]


def pilot(tables: dict[str, pd.DataFrame], config: Config, manifest: pd.DataFrame, extra_arm: str) -> dict:
    scores = tables["pilot_scores"]
    difficulty = manifest.set_index("task_id")["subset"]
    arms = [a for a in config.arms if a in set(scores["arm"])]
    rows = quality_rows(scores)
    probe = scores[scores["run"] == "p4"]
    return {
        "arms": [{"arm": a, "model": config.arms[a].model, "thinking": config.arms[a].thinking,
                  "effort": config.arms[a].effort} for a in arms],
        "results": [{"arm": arm, "family": family, "difficulty": level, "run": g["run"].iloc[0], **arm_row(g)}
                    for arm in arms for family, level, g in groups(rows[rows["arm"] == arm], difficulty)],
        "same_tasks_as_extra_arm": {"extra_arm": extra_arm, "results": on_the_same_tasks(rows, arms, extra_arm)},
        "noise": noise(scores, arms), "shared_misses": shared_misses(scores, tables["pilot_bank"]),
        "latency": {
            "results": latency(scores, arms), "first_request_utc": probe["sent_at"].min() if len(probe) else None,
            "last_request_utc": probe["sent_at"].max() if len(probe) else None,
            "note": "One laptop on one network, one request at a time. Thinking comes before the first visible text, "
                    "so it is part of that wait. Tokens per second are all output tokens, thinking included, over the "
                    "whole time.",
        },
        "bank": bank_rows(tables["pilot_bank"], difficulty), "caveats": CAVEATS,
        "spend": spend_summary(tables, config.caps["usd"]),
    }


# Part B


def unit_costs(scores: pd.DataFrame, config: Config) -> pd.DataFrame:
    """Mean cost per request for each arm and family: billed in a batch, and at list price for a live request."""
    ok = scores[scores["status"] == "succeeded"]
    batch = ok[ok["run"].map(lambda r: config.runs[r].mode == "batch")].groupby(["arm", "family"])
    table = pd.DataFrame({"requests": batch.size(), "batch_usd": batch["billed_cost_usd"].mean(),
                          "live_usd": batch["list_cost_usd"].mean()})
    probe = ok[ok["run"] == "p4"].groupby(["arm", "family"])["billed_cost_usd"].mean()
    table["live_usd"] = probe.reindex(table.index).fillna(table["live_usd"])
    return table


def missing_calibration(scores: pd.DataFrame, config: Config) -> dict[tuple[str, str], int]:
    """Calibration tasks an arm has no batch answer for yet. Part B fits on them, so it would have to buy them."""
    wanted = config.run_tasks("p1")
    have = scores[scores["run"].isin(QUALITY_RUN)].groupby(["arm", "family"])["task_id"].nunique()
    return {(a, f): n - int(have.get((a, f), 0)) for a in config.arms for f, n in wanted.items()}


def precision(scores: pd.DataFrame, extra_arm: str) -> list[dict]:
    """How finely each sample size could tell two arms apart: the 95% half-width of their difference in quality.

    Both arms answer the same tasks, so only tasks where one is right and the other wrong add to the variance.
    The pair with the widest interval is reported, among the arms that answered every calibration task.
    """
    rows, out = quality_rows(scores), []
    for family, sizes in (("mmlu_pro", MMLU_SIZES), ("livecodebench", [n for n in CODE_SIZES if n])):
        mine = rows[(rows["family"] == family) & (rows["arm"] != extra_arm)]
        right = mine.pivot(index="task_id", columns="arm", values="quality").dropna()
        pairs = {(a, b): right[a] - right[b] for a, b in combinations(right.columns, 2)}
        if not pairs or len(right) < 2:
            continue
        pair, gap = max(pairs.items(), key=lambda item: item[1].std(ddof=0))
        out.append({"family": family, "pair": list(pair), "disagree": share(int((gap != 0).sum()), len(gap)),
                    "half_width": {str(n): 1.959963984540054 * gap.std(ddof=0) / math.sqrt(n) for n in sizes}})
    return out


def plan_grid(scores: pd.DataFrame, config: Config, extra_arm: str) -> dict:
    """The projected bill of Part B for every combination of sizes, with and without the arm p1 left out.

    Calibration answers already paid for cost nothing more. The extra arm answered only part of them.
    """
    unit = unit_costs(scores, config)
    probe = config.run_tasks("p4")
    missing = missing_calibration(scores, config)
    plans = []
    for with_extra in (False, True):
        arms = [a for a in config.arms if a in unit.index.get_level_values("arm") and (with_extra or a != extra_arm)]
        for mmlu in MMLU_SIZES:
            for code in CODE_SIZES:
                sizes = {f: n for f, n in (("mmlu_pro", mmlu), ("livecodebench", code)) if n}
                parts = pd.DataFrame({a: {
                    "main": sum(n * unit.at[(a, f), "batch_usd"] for f, n in sizes.items()),
                    "repeat": sum(math.ceil(n * REPEAT_SHARE) * unit.at[(a, f), "batch_usd"] for f, n in sizes.items()),
                    "latency": sum(n * unit.at[(a, f), "live_usd"] for f, n in probe.items()),
                    "calibration": sum(missing[a, f] * unit.at[(a, f), "batch_usd"] for f in sizes),
                } for a in arms}) * SAFETY
                total = float(parts.to_numpy().sum())
                plans.append({"mmlu_pro": mmlu, "livecodebench": code, "with_extra_arm": with_extra, "arms": len(arms),
                              **{f"{k}_usd": v for k, v in parts.sum(axis=1).items()}, "total_usd": total,
                              "usd_by_arm": parts.sum().to_dict(), "fits": {str(b): total <= b for b in BUDGETS}})
    rows = [{"arm": a, "family": f, "calibration_tasks_missing": missing[a, f], **r}
            for (a, f), r in unit.to_dict("index").items()]
    return {"safety_factor": SAFETY, "repeat_share": REPEAT_SHARE, "extra_arm": extra_arm, "budgets_usd": list(BUDGETS),
            "unit_costs": rows, "plans": plans, "precision": precision(scores, extra_arm)}


def recommend(plan: dict, pilot: dict, mmlu: int, code: int, limit: int) -> dict:
    """The chosen plan, without the extra arm. Its reason quotes the results, so the two cannot drift apart."""
    chosen, larger = (next(p for p in plan["plans"] if (p["mmlu_pro"], p["livecodebench"], p["with_extra_arm"])
                           == (n, code, False)) for n in (mmlu, max(MMLU_SIZES)))
    bigger = [p for p in plan["plans"] if p["mmlu_pro"] >= mmlu and p["livecodebench"] >= code
              and not p["with_extra_arm"] and p["fits"][str(limit)]]
    if bigger != [chosen]:
        raise ValueError(f"{mmlu} and {code} tasks are not the largest plan within ${limit}")
    points = {n: 100 * next(p for p in plan["precision"] if p["family"] == "mmlu_pro")["half_width"][str(n)]
              for n in (mmlu, max(MMLU_SIZES))}
    extra, model = plan["extra_arm"], {a["arm"]: a["model"] for a in pilot["arms"]}
    sibling = next(a for a in model if a != extra and model[a] == model[extra])
    same = {(r["arm"], r["family"]): r for r in pilot["same_tasks_as_extra_arm"]["results"]}
    families = [f for a, f in same if a == extra]
    if any(same[extra, f]["quality"]["count"] != same[sibling, f]["quality"]["count"] for f in families):
        raise ValueError(f"{extra} and {sibling} no longer score the same, so the reason has to be written again")
    saved = sorted(1 - same[extra, f]["list_cost_usd"]["mean"] / same[sibling, f]["list_cost_usd"]["mean"]
                   for f in families)
    tasks = sum(same[extra, f]["tasks"] for f in families)
    most, dearer = max(MMLU_SIZES), larger["total_usd"] - chosen["total_usd"]
    reason = (f"It is the largest plan that fits the standing limit of ${limit} a month, and it measures the gap "
              f"between any two arms to about {points[mmlu]:.1f} points on multiple choice, while {most:,} tasks "
              f"would cost ${dearer:.0f} more to reach {points[most]:.1f}. "
              f"`{extra}` stays out, because on the {tasks} tasks that both Opus arms answered it scored the same as "
              f"`{sibling}` and cost only {100 * saved[0]:.0f}% to {100 * saved[-1]:.0f}% less.")
    return {**chosen, "limit_usd": limit, "reason": reason}
