"""Apply the stop rule on cost once, right after block 1 of the main run is charged. Writes results/live/stop_rule.json.

The rule is in tollgate.live.stop_rule and in the gate prompt. It was fixed before the first evaluation request and
looks at cost alone. This file is the record of what it said at that moment, so it is not rebuilt later.
"""

from tollgate.live.__main__ import _runner
from tollgate.live.config import load_config
from tollgate.live.stop_rule import MAIN, STEP, stop_rule
from tollgate.results import Run


def main() -> None:
    run = Run(__file__)
    runner = _runner(load_config())
    counts = runner.block_counts(MAIN)
    if {c["block"] for c in counts} != {1} or runner.ledger.in_flight:
        raise SystemExit("the rule is applied once, when block 1 is charged and nothing else is out")
    found = stop_rule(runner)
    run.write("live/stop_rule", {
        "rule": f"if spent plus the rest at the measured means is over the cap, keep the largest multiple of {STEP} "
                "MMLU-Pro tasks that fits", **found, "block_1": counts})
    kept = "all of them" if found["mmlu_pro_kept"] == found["mmlu_pro_planned"] else "fewer than planned"
    print(f"spent ${found['spent_usd']:.2f}, gate total ${found['total_usd']:.2f} at the measured means and "
          f"${found['total_with_the_safety_factor_usd']:.2f} with the safety factor, cap ${found['cap_usd']:.2f}. "
          f"MMLU-Pro tasks kept: {found['mmlu_pro_kept']:,}, {kept}")


if __name__ == "__main__":
    main()
