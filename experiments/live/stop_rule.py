"""Apply the stop rule on cost and record what it said. Appends to results/live/stop_rule.json.

The rule is in tollgate.live.stop_rule and in the gate prompt. It was fixed before the first evaluation request and
looks at cost alone. It is applied three times, each time with nothing else out: when the calibration has given the new
prompt a price, before the main run because Shaurya made it larger, and right after block 1 of the main run is charged.
This file is the record of those moments, so it is not rebuilt later.
"""

import json

from tollgate.live.__main__ import _runner
from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.stop_rule import MAIN, STEP, stop_rule
from tollgate.results import Run

CALIBRATION, FILE = "c0", LIVE_RESULTS / "stop_rule.json"
ASK_ABOVE = 60.0  # Shaurya's condition for the larger run: a gate total above this, with the safety factor, stops it


def moment(runner, before: list[dict]) -> str:
    blocks = {c["block"] for c in runner.block_counts(MAIN)}
    if not runner.ledger.in_flight and not runner.plan(CALIBRATION):
        if not blocks:
            return "before the main run, with more tasks" if before else "after the calibration"
        if blocks == {1} and all(g.block > 1 for g in runner.plan(MAIN)):
            return "after block 1"
    raise SystemExit("the rule is applied when the calibration or block 1 has ended and nothing else is out")


def main() -> None:
    run = Run(__file__)
    runner = _runner(load_config())
    before = json.loads(FILE.read_text())["applied"] if FILE.exists() else []
    when, found = moment(runner, before), stop_rule(runner)
    if when in [a["when"] for a in before]:
        raise SystemExit(f"the rule has already been applied {when}")
    run.write("live/stop_rule", {
        "rule": f"if spent plus the rest at the measured means is over the cap, keep the largest multiple of {STEP} "
                "MMLU-Pro tasks that fits",
        "applied": [*before, {"when": when, **found, "ask_above_usd": ASK_ABOVE,
                              "answers": runner.block_counts(MAIN if before else CALIBRATION)}]})
    kept = "all of them" if found["mmlu_pro_kept"] == found["mmlu_pro_planned"] else "fewer than planned"
    print(f"{when}: spent ${found['spent_usd']:.2f}, gate total ${found['total_usd']:.2f} at the measured means and "
          f"${found['total_with_the_safety_factor_usd']:.2f} with the safety factor, cap ${found['cap_usd']:.2f}. "
          f"MMLU-Pro tasks kept: {found['mmlu_pro_kept']:,}, {kept}")
    if found["total_with_the_safety_factor_usd"] > ASK_ABOVE:
        raise SystemExit(f"over ${ASK_ABOVE:.0f} with the safety factor: nothing is sent, Shaurya decides")


if __name__ == "__main__":
    main()
