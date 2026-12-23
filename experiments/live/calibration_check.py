"""Did the new calibration keep the two rules, and what is left to buy? Writes results/live/calibration_check.json.

The rules are in the amendment of docs/live/ANALYSIS-PLAN-2B.md and were committed before the first answer existed:

  refusals  `haiku-low` refused on more than 2% of its coding answers is dropped everywhere. Any other arm refused on
            more than 2% in a family stops the run.
  format    an arm with no letter in more than 2% of its complete multiple-choice answers stops the run.

It says nothing about quality. The cost of the rest is what Shaurya is told before the main run. Run it after
`python -m tollgate.live grade`, and before the main run.
"""

from tollgate.live import tables
from tollgate.live.__main__ import _runner
from tollgate.live.config import load_config
from tollgate.live.evaluation import RETIRED
from tollgate.live.report import share
from tollgate.live.stop_rule import rest_of_gate
from tollgate.results import Run

CALIBRATION, LIMIT, MAY_BE_DROPPED, CODING_TASKS = "c0", 0.02, ("haiku-low", "livecodebench"), 88


def main() -> None:
    run, config = Run(__file__), load_config()
    runner = _runner(config)
    if runner.ledger.in_flight or runner.plan(CALIBRATION) or runner.ledger.started("c1"):
        raise SystemExit("run it when the calibration has ended and before the main run starts")
    asked = tables.read(runner.store, "requests")
    t = asked[asked["run"] == CALIBRATION].merge(tables.read(runner.store, "responses"), on="request_id")
    t = t[t["status"] == "succeeded"].merge(tables.read(runner.store, "grades"), on="request_id", validate="one_to_one")
    rows, drop, stop = [], False, []
    for (family, arm), g in t.groupby(["family", "arm"]):
        # An arm that was dropped stopped after its first chunks, but the rule counts against all of its tasks.
        complete = g[~g["outcome"].isin(("refused", "truncated"))]
        row = {"arm": arm, "family": family, "answers": len(g),
               "refused": share(int((g["outcome"] == "refused").sum()), len(g)),
               "cut_off": int((g["outcome"] == "truncated").sum()), "complete": len(complete),
               "unreadable": share(int((~complete["parse_ok"]).sum()), len(complete)),
               "billed_usd_mean": float(g["billed_cost_usd"].mean())}
        if (arm, family) == MAY_BE_DROPPED:
            drop = row["refused"]["count"] > LIMIT * CODING_TASKS
        elif row["refused"]["share"] > LIMIT:
            if arm not in RETIRED:
                stop.append(f"{arm} was refused on {row['refused']['share']:.1%} of {family}")
        if family == "mmlu_pro" and row["unreadable"]["share"] > LIMIT:
            stop.append(f"{arm}: no letter in {row['unreadable']['share']:.1%} of its complete answers")
        rows.append(row)
    order = {a: i for i, a in enumerate(config.arms)}
    rows.sort(key=lambda r: (r["family"] != "mmlu_pro", order[r["arm"]]))
    rest, safe = rest_of_gate(runner), rest_of_gate(runner, multiplier=config.caps["measured_multiplier"])
    left = {r.id: runner.progress(r.id)["left"] for r in config.open_runs}
    spent = runner.ledger.actual_usd
    run.write("live/calibration_check", {
        "limit": LIMIT, "drop_haiku_low": drop, "stop": stop, "arms": rows, "requests_left": left,
        "refused": share(sum(r["refused"]["count"] for r in rows), sum(r["answers"] for r in rows)),
        "spent_usd": spent, "rest_usd": rest, "total_usd": spent + sum(rest.values()),
        "total_with_the_safety_factor_usd": spent + sum(safe.values()), "cap_usd": runner.ledger.cap})
    for r in rows:
        print(f"{r['arm']:11s} {r['family']:14s} {r['answers']:4d} answers, {r['refused']['count']} refused, "
              f"{r['cut_off']} cut off, {r['unreadable']['count']} of {r['complete']} complete ones unreadable, "
              f"${r['billed_usd_mean']:.5f} each")
    print(f"requests left: {left}")
    print(f"spent ${spent:.2f}, rest {', '.join(f'{k} ${v:.2f}' for k, v in rest.items())}, total "
          f"${spent + sum(rest.values()):.2f} at the measured means, ${spent + sum(safe.values()):.2f} with the factor")
    print("DROP haiku-low EVERYWHERE" if drop else "haiku-low stays")
    print("STOP: " + "; ".join(stop) if stop else "both rules are kept")


if __name__ == "__main__":
    main()
