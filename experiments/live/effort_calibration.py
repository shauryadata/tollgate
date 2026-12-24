"""What the two Opus arms of Gate 2C did so far, and what the rest of the gate should cost.

    python experiments/live/effort_calibration.py           after the calibration and before the main run.
                                                            Writes results/live/effort_calibration.json
    python experiments/live/effort_calibration.py block1    the same again after block 1 of the main run.
                                                            Writes results/live/effort_after_block_1.json

Two rules, both fixed by the gate's prompt and by docs/live/ANALYSIS-PLAN-2C.md before the first answer existed:

  refusals  An arm that is refused on more than 2% of its answers in a family leaves the run and the menu `wide`.
            Its answers stay as a record. Nothing is reworded and nothing is asked again.
  money     The rest of the gate is projected from the measured means, as Gate 2B's stop rule did. If what is spent
            plus that projection is above the cap, both arms do not fit. Then nothing more is sent and Shaurya is
            asked. No task and no arm is dropped here. The total with the harness's safety factor is printed beside it.

It says the quality too, because the calibration tables have it for every arm. No decision follows from it. Run it
after `python -m tollgate.live grade`, when nothing is in flight.
"""

import sys

from tollgate.live import tables
from tollgate.live.__main__ import _runner
from tollgate.live.config import load_config
from tollgate.live.effort import MAIN
from tollgate.live.report import share
from tollgate.live.stop_rule import rest_of_gate
from tollgate.results import Run

CALIBRATION, LIMIT = "d0", 0.02
STAGES = {"calibration": (CALIBRATION, "live/effort_calibration"), "block1": (MAIN, "live/effort_after_block_1")}


def arms(t, order: dict[str, int]) -> tuple[list[dict], list[str]]:
    """One row per arm and family, and the arms that were refused too often."""
    rows, leaves = [], []
    for (family, arm), g in t.groupby(["family", "arm"]):
        complete = g[~g["outcome"].isin(("refused", "truncated"))]
        row = {"arm": arm, "family": family, "answers": len(g), "right": share(int(g["quality"].sum()), len(g)),
               "refused": share(int((g["outcome"] == "refused").sum()), len(g)),
               "cut_off": int((g["outcome"] == "truncated").sum()), "complete": len(complete),
               "unreadable": share(int((~complete["parse_ok"]).sum()), len(complete)),
               "thinking_tokens_mean": float(g["thinking_tokens"].mean()),
               "billed_usd_mean": float(g["billed_cost_usd"].mean())}
        if row["refused"]["share"] > LIMIT and arm not in leaves:
            leaves.append(arm)
        rows.append(row)
    return sorted(rows, key=lambda r: (r["family"] != "mmlu_pro", order[r["arm"]])), leaves


def main(stage: str = "calibration") -> None:
    name, out = STAGES[stage]
    run, config = Run(__file__), load_config()
    runner = _runner(config)
    started = runner.ledger.started(MAIN)
    if runner.ledger.in_flight or runner.plan(CALIBRATION) or started != (stage == "block1"):
        raise SystemExit("run it when nothing is in flight: after the calibration and before the main run, or with "
                         "`block1` after the first block of the main run")
    asked = tables.read(runner.store, "requests")
    t = asked[asked["run"] == name].merge(tables.read(runner.store, "responses"), on="request_id")
    t = t[t["status"] == "succeeded"].merge(tables.read(runner.store, "grades"), on="request_id", validate="one_to_one")
    rows, leaves = arms(t, {a: i for i, a in enumerate(config.arms)})
    factor = config.caps["measured_multiplier"]
    rest, safe = rest_of_gate(runner), rest_of_gate(runner, multiplier=factor)
    left = {r.id: runner.progress(r.id)["left"] for r in config.open_runs}
    spent, cap = runner.ledger.actual_usd, runner.ledger.cap
    fits = spent + sum(rest.values()) <= cap
    run.write(out, {
        "stage": stage, "run": name, "limit": LIMIT, "leaves_the_wide_menu": leaves, "both_arms_fit": fits,
        "arms": rows, "requests_left": left, "spent_usd": spent, "rest_usd": rest,
        "total_usd": spent + sum(rest.values()), "safety_factor": factor,
        "total_with_the_safety_factor_usd": spent + sum(safe.values()), "cap_usd": cap})
    for r in rows:
        print(f"{r['arm']:9s} {r['family']:14s} {r['answers']:4d} answers, {r['right']['count']} right, "
              f"{r['refused']['count']} refused, {r['cut_off']} cut off, {r['unreadable']['count']} unreadable, "
              f"{r['thinking_tokens_mean']:.0f} thinking tokens, ${r['billed_usd_mean']:.5f} each")
    print(f"requests left: {left}")
    print(f"spent ${spent:.2f}, rest {', '.join(f'{k} ${v:.2f}' for k, v in rest.items())}, total "
          f"${spent + sum(rest.values()):.2f} at the measured means, ${spent + sum(safe.values()):.2f} with the factor "
          f"of {factor}, cap ${cap:.2f}")
    print("LEAVES THE WIDE MENU: " + ", ".join(leaves) if leaves else "no arm was refused too often")
    print("both arms fit under the cap" if fits else "STOP AND ASK SHAURYA: both arms do not fit under the cap")


if __name__ == "__main__":
    main(*sys.argv[1:])
