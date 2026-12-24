"""Gate 2C, part A: does Opus need its highest effort on these tasks? Writes results/live/effort.json.

Seven arms on the same tasks: Gate 2B's five and Opus at low and at medium effort. Also part B on the wide menu, which
comes out of the same frontiers. Reads only what is in git and sends nothing. docs/live/ANALYSIS-PLAN-2C.md fixes what
is computed, and the number, before the first evaluation answer of a new arm existed.
"""

from pathlib import Path

import pandas as pd

from tollgate.live import analysis as A
from tollgate.live import effort as F
from tollgate.live import evaluation as E
from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.report import spend_summary
from tollgate.live.routing import RESAMPLE_SPLITS
from tollgate.results import Run


def load(folder: Path = LIVE_RESULTS) -> dict:
    config = load_config()
    spend, plans = (pd.read_csv(folder / f"effort_{name}.csv") for name in ("spend", "plans"))
    return {"answers": F.load_answers(folder), "planned": config.run_tasks(F.MAIN), "spend": spend, "plans": plans,
            "cap": config.cap("2C")}


def effort(data: dict, resamples: int = A.RESAMPLES, workers: int = 5) -> dict:
    answers, planned = data["answers"], data["planned"]
    options = {"resamples": resamples, "workers": workers}
    done = F.finished(answers, planned)
    arms = tuple(a for a in F.WIDE if done.get(a, True))
    menus = F.menus(arms)
    ev, kept, left_out = F.table(answers, "eval", arms)
    cal, _, _ = F.table(answers, "cal", arms)
    found = F.frontiers(ev, menus, **options)
    added = F.menu_difference(found)
    number, second = ([r for r in added if r["workload"] == "pooled" and r["budget"] == b][0]
                      for b in (F.FIRST, F.SECOND))
    curse, picks = A.planned_and_delivered(cal, ev, "wide", menus, F.FRACTIONS)
    first, again, counts, _ = F.two_answers(answers, arms)
    return {
        "finished": done, "menus": {name: list(names) for name, (names, _) in menus.items()},
        "tasks": {"asked": planned, "in_the_table": kept.groupby("family").size().to_dict(), "left_out": left_out},
        "budgets": F.FRACTIONS, "margin": F.MARGIN,
        "arms": F.arms_table(ev, kept, answers), "against_reference": F.against_reference(ev, resamples),
        "steps": F.effort_steps(ev, resamples),
        "shadow_prices": {m: A.shadow_prices(ev, menus, m, F.FRACTIONS) for m in menus},
        "number": number, "at_50pct": second, "menu_difference": added,
        "frontiers": found["rows"], "curves": found["curves"], "resamples": resamples,
        "splits_per_resample": RESAMPLE_SPLITS, "largest_path_difference": found["largest_path_difference"],
        "optimizers_curse": [r for r in curse if r["protocol"] == "60_splits"], "picks": picks,
        "two_samples": {"tasks": counts, "rows": {m: A.two_samples(first.menu(*menus[m]), again.menu(*menus[m]),
                                                                   fractions=F.FRACTIONS, **options) for m in menus}},
        "by_category": E.by_category(ev, arms), "noise": E.noise(answers, F.NEW_ARMS),
        "calibration": F.calibration(answers), "refusals": F.refusals(answers),
        "spend": spend_summary(data["spend"], data["plans"], data["cap"]),
    }


def main() -> None:
    run = Run(__file__, seeds={"splits": "0..59", "bootstrap": A.SEED})
    found = effort(load())
    run.write("live/effort", found)
    n = found["number"]
    print(f"best mix of wide minus best mix of claude5 at 25%: {100 * n['mix_difference']:.2f} points "
          f"[{100 * n['mix_interval']['low']:.2f}, {100 * n['mix_interval']['high']:.2f}]")


if __name__ == "__main__":
    main()
