"""A small made-up world in the form of the committed tables, for the reports of Gate 2C. It says nothing real."""

import numpy as np
import pandas as pd

from tollgate.live import effort as F
from tollgate.live import evaluation as E

SUBSETS = {"mmlu_pro": ("law", "math", "biology", "physics"), "livecodebench": ("easy", "medium", "hard")}
SIZES = {"eval": {"mmlu_pro": 120, "livecodebench": 60}, "cal": {"mmlu_pro": 16, "livecodebench": 12}}
TWICE = {"mmlu_pro": 40, "livecodebench": 24}  # evaluation tasks with a second answer
RUNS = {False: {("cal", "mmlu_pro"): "c0", ("cal", "livecodebench"): "b0", "eval": "c1", "second": "c2"},
        True: {("cal", "mmlu_pro"): "d0", ("cal", "livecodebench"): "d0", "eval": "d1", "second": "d2"}}


def manifest() -> pd.DataFrame:
    rows = [{"task_id": f"{family}:{split}{i}", "family": family, "subset": SUBSETS[family][i % len(SUBSETS[family])],
             "split": split, "order": i} for split, sizes in SIZES.items() for family, n in sizes.items()
            for i in range(n)]
    return pd.DataFrame(rows).assign(task_index=range(len(rows)))


def scores(m: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """One row per arm, task, and sample. Dearer arms are right more often, and hard tasks cost more to answer."""
    rng, rows = np.random.default_rng(seed), []
    hard = dict(zip(m["task_id"], rng.normal(size=len(m)), strict=True))
    for j, arm in enumerate(F.WIDE):
        new = arm in F.NEW_ARMS
        for t in m.itertuples():
            samples = [(0, RUNS[new].get((t.split, t.family)) or RUNS[new]["eval"])]
            if t.split == "eval" and t.order < TWICE[t.family]:
                samples.append((1, RUNS[new]["second"]))
            for sample, run in samples:
                right = int(0.8 * hard[t.task_id] + 0.6 * rng.normal() < 0.2 + 0.25 * j)
                thinking = int(np.exp(4 + 0.5 * j + 0.6 * hard[t.task_id] + 0.3 * rng.normal()))
                cost = (j + 1) * (300 + 4 * thinking) * 1e-6
                rows.append({
                    "task_id": t.task_id, "family": t.family, "arm": arm, "run": run, "sample_index": sample,
                    "prompt": E.WORDING[t.family], "quality": right, "parse_ok": True,
                    "parsed_answer": "ABCD"[int(rng.integers(4))] if t.family == "mmlu_pro" else None,
                    "outcome": "correct" if right else "wrong", "status": "succeeded", "stop_reason": "end_turn",
                    "attempts": 1, "input_tokens": 300, "output_tokens": thinking + 20, "thinking_tokens": thinking,
                    "list_cost_usd": cost, "billed_cost_usd": cost / 2, "first_text_seconds": None,
                    "total_seconds": None, "sent_at": "2026-12-24T00:00:00Z"})
    return pd.DataFrame(rows)


def public_tests(rows: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """The public tests pass on most right answers of the probes and on some wrong ones."""
    rng = np.random.default_rng(seed)
    mine = rows[(rows["family"] == "livecodebench") & rows["arm"].isin(["haiku-med", "haiku-high"])]
    passed = rng.random(len(mine)) < np.where(mine["quality"] == 1, 0.95, 0.4)
    return pd.DataFrame({"task_id": mine["task_id"].to_numpy(), "arm": mine["arm"].to_numpy(),
                         "run": mine["run"].to_numpy(), "sample_index": mine["sample_index"].to_numpy(),
                         "public_tests": 2, "ran": True, "all_passed": passed, "tests_passed": 2 * passed,
                         "share_passed": passed * 1.0, "timed_out": False})


def write(folder, monkeypatch) -> pd.DataFrame:
    """Put the world where the loaders look, and return its rows."""
    m = manifest()
    monkeypatch.setattr(E, "load_manifest", lambda: m)
    rows = scores(m)
    rows.head(0).to_csv(folder / "pilot_scores.csv", index=False)
    rows.to_csv(folder / "eval_scores.csv", index=False)
    public_tests(rows).to_csv(folder / "public_tests.csv", index=False)
    pd.DataFrame([{"task_id": t, "model_id": model, "quality_ours": 1, "quality_bank": 1, "cost_usd": 0.01}
                  for t in m["task_id"] for model in E.BANK5]).to_csv(folder / "bank_scores.csv", index=False)
    new = rows[rows["arm"].isin(F.NEW_ARMS)]
    spend = new.groupby(["run", "arm", "family"], as_index=False).agg(requests=("task_id", "size"),
                                                                     billed_usd=("billed_cost_usd", "sum"))
    spend.assign(chunk_id="x", mode="batch", projected_usd=spend["billed_usd"] * 1.5, worst_case_usd=1.0,
                 basis="made up", sent_at="2026-12-24T00:00:00Z").to_csv(folder / "effort_spend.csv", index=False)
    spend.assign(usd=spend["billed_usd"] * 1.2, basis="made up", time="2026-12-24T00:00:00+00:00")[
        ["run", "arm", "family", "requests", "usd", "basis", "time"]].to_csv(folder / "effort_plans.csv", index=False)
    return rows
