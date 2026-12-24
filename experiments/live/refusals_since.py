"""What was still refused after the MMLU-Pro prompt was changed on Dec 23, and why.

Writes results/live/refusals_since.json. Reads the tables of the live runs in data/live and sends nothing.
refusal_check.py covers what came before.
"""

import pandas as pd

from tollgate.live import tables
from tollgate.live.bank import load_manifest
from tollgate.live.config import load_config
from tollgate.live.store import Store
from tollgate.results import Run

RUNS = ("cprobe", "c0", "c1", "c2", "c4")


def answers() -> pd.DataFrame:
    """Every request of the new runs that came back with a message. A request that failed was not refused."""
    store = Store("2B")
    requests, responses, grades = (tables.read(store, name) for name in ("requests", "responses", "grades"))
    t = requests[requests["run"].isin(RUNS)].merge(responses, on="request_id", validate="one_to_one")
    t = t[t["status"] == "succeeded"].merge(grades[["request_id", "quality"]], on="request_id", how="left")
    return t.assign(refused=t["stop_reason"] == "refusal",
                    subset=t["task_id"].map(load_manifest().set_index("task_id")["subset"]))


def refused_tasks(t: pd.DataFrame) -> list[dict]:
    """Each task that was refused at least once: by which arms, and which arms answered it."""
    rows = []
    for task, mine in t[t["task_id"].isin(t.loc[t["refused"], "task_id"])].groupby("task_id"):
        bad, good = mine[mine["refused"]], mine[~mine["refused"]]
        rows.append({
            "task_id": task, "family": mine["family"].iloc[0], "subset": mine["subset"].iloc[0],
            "categories": sorted(set(bad["refusal_category"])),
            "refused": [{"arm": r.arm, "run": r.run} for r in bad.sort_values("sent_at").itertuples()],
            "answered": [{"arm": r.arm, "run": r.run, "quality": int(r.quality)}
                         for r in good.sort_values("sent_at").itertuples()]})
    return sorted(rows, key=lambda r: (r["family"] != "mmlu_pro", r["task_id"]))


def main() -> None:
    run, config = Run(__file__), load_config()
    t = answers()
    if t["quality"].isna().any():
        raise SystemExit("some answers have no grade yet, run `python -m tollgate.live grade` first")
    chunks = t.groupby("chunk_id")["refused"].agg(["sum", "size"])
    first, limit = config.batch["first_chunk"], config.batch["max_refused_share"]
    found = {
        "runs": list(RUNS), "limit": limit,
        "by_prompt": [{"family": f, "prompt": p, "requests": len(g), "refused": int(g["refused"].sum()),
                       "categories": g.loc[g["refused"], "refusal_category"].value_counts().to_dict()}
                      for (f, p), g in t.groupby(["family", "prompt"])],
        "tasks": refused_tasks(t),
        "batches": len(chunks), "batches_over_the_limit": chunks.index[chunks["sum"] / chunks["size"] > limit].tolist(),
        "small_batches_with_one_refusal": int(((chunks["size"] < first) & (chunks["sum"] == 1)).sum()),
        "billed_usd": float(t.loc[t["refused"], "billed_cost_usd"].sum())}
    run.write("live/refusals_since", found)
    for r in found["by_prompt"]:
        print(r)
    for r in found["tasks"]:
        print(r["task_id"], r["subset"], r["categories"], [x["arm"] for x in r["refused"]])


if __name__ == "__main__":
    main()
