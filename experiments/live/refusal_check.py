"""Why the first main run stopped after block 1: which requests were refused, and whether anything changed on our side.

Writes results/live/refusal_check.json. Reads the saved answers of both gates and sends nothing. The refusal rule of
Gate 2B stopped the run, because an arm was refused on more than 2% of a block. All of this is about the bank's prompt.
"""

from collections import Counter

import pandas as pd

from tollgate.live.__main__ import _runner
from tollgate.live.build import request_row
from tollgate.live.config import load_config
from tollgate.live.costs import response_costs
from tollgate.results import Run

DAYS = {"p1": "2026-12-22", "p2": "2026-12-22", "b0": "2026-12-23", "b1": "2026-12-23"}
DOCS = "https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/reference/categories"


def answers(runner) -> pd.DataFrame:
    """Every answer of the four runs, with how it ended and what it cost. No text."""
    subset = runner.manifest.set_index("task_id")["subset"]
    rows = []
    for chunk, state in runner.ledger.chunks.items():
        if state.estimate.run not in DAYS or state.closed is None or not runner.store.has_raw(chunk):
            continue
        sent = {r["custom_id"]: r for r in runner.store.requests(chunk)}
        for line in runner.store.results(chunk):
            request, message = sent[line["custom_id"]], line["result"]["message"]
            why = message.get("stop_details") or {}
            rows.append({"run": request["run"], "arm": request["arm"], "family": request["family"],
                         "task_id": request["task_id"], "subset": subset[request["task_id"]], "chunk": chunk,
                         "sent": state.estimate.time, "refused": message["stop_reason"] == "refusal",
                         "category": why.get("category"), "says": why.get("explanation"),
                         "output_tokens": message["usage"]["output_tokens"],
                         "billed": response_costs(runner.config, request["model"], message, batch=True)[1]})
    return pd.DataFrame(rows)


def same_requests(runner, run: str = "p1") -> dict:
    """Build yesterday's requests again with today's code and compare the hash of every body."""
    before = {r["custom_id"]: r["request_sha256"] for c, s in runner.ledger.chunks.items()
              if s.estimate.run == run and not (s.closed and s.closed.kind == "void") for r in runner.store.requests(c)}
    now = {s.custom_id: request_row(runner.config.for_run(run), s, runner.text(s), 1)["request_sha256"]
           for s in runner.specs(run)}
    return {"run": run, "requests": len(before), "identical": sum(now[c] == h for c, h in before.items())}


def count(rows: pd.DataFrame) -> dict:
    return {"refused": int(rows["refused"].sum()), "of": len(rows)}


def main() -> None:
    run, config = Run(__file__), load_config()
    pilot, active = (_runner(config, gate=g) for g in ("2A", "2B"))
    t = pd.concat([answers(pilot), answers(active)])
    main_run = t[t["run"] == "b1"]
    choice = main_run[main_run["family"] == "mmlu_pro"]
    # The categories in which every Sonnet and Opus arm was refused every time today.
    strong = choice[choice["arm"].isin(("sonnet-low", "sonnet-med", "opus-xhigh"))]
    always = sorted(s for s, mine in strong.groupby("subset") if mine["refused"].all())
    days = [{"arm": arm, "categories": always, **{day: count(t[(t["arm"] == arm) & t["subset"].isin(always) & t[
        "run"].isin(runs)]) for day, runs in (("2026-12-22", ("p1", "p2")), ("2026-12-23", ("b1",)))}}
            for arm in config.runs["b1"].arms]
    refused = t[t["refused"]]
    run.write("live/refusal_check", {
        "limit": config.batch["max_refused_share"],
        "runs": [{"run": r, "day": DAYS[r], "family": f, "arm": a, **count(g)} for (r, f, a), g in t.groupby(
            ["run", "family", "arm"])],
        "block_1_by_category": [{"category": s, "arm": a, **count(g)} for (s, a), g in choice.groupby(
            ["subset", "arm"])],
        "the_same_categories_on_both_days": days,
        "batches_of_haiku_off": [{"chunk": c, "sent": g["sent"].iloc[0], **count(g)} for c, g in choice[
            choice["arm"] == "haiku-off"].groupby("chunk")],
        "mmlu_pro_batches_in_order": [{"chunk": c, "sent_utc": g["sent"].iloc[0][:19], **count(g)} for c, g in sorted(
            t[t["family"] == "mmlu_pro"].groupby("chunk"), key=lambda pair: pair[1]["sent"].iloc[0])],
        "refusal_categories": dict(Counter(refused["category"])), "what_the_api_says": sorted(set(refused["says"])),
        "before_any_output": int((main_run["refused"] & (main_run["output_tokens"] == 0)).sum()),
        "billed_usd": {"refused": float(main_run.loc[main_run["refused"], "billed"].sum()),
                       "block_1": float(main_run["billed"].sum())},
        "tasks_that_no_arm_refused": {"tasks": int((~choice.groupby("task_id")["refused"].any()).sum()),
                                      "of": choice["task_id"].nunique()},
        "our_requests_did_not_change": same_requests(pilot), "docs": DOCS})
    for d in days:
        print(f"{d['arm']:11s} {', '.join(always)}: {d['2026-12-22']} on Dec 22, {d['2026-12-23']} on Dec 23")
    print("identical request bodies:", same_requests(pilot))


if __name__ == "__main__":
    main()
