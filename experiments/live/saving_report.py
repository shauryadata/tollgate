"""Gate 2C, part B: what the router is worth in money. Writes results/live/saving.json.

Gate 2B measured the router in points at equal cost. This reads the same two frontiers the other way: at the quality
the router delivers for a budget, how much more does the best mix of single arms pay? It is the same result in other
units. For the menu `claude5` it was added after Gate 2B's results were known, and the file says so.

Reads only what is in git and sends nothing. docs/live/ANALYSIS-PLAN-2C.md fixes the number before this was run.
"""

from pathlib import Path

import pandas as pd

from tollgate import results
from tollgate.live import analysis as A
from tollgate.live import effort as F
from tollgate.live import evaluation as E
from tollgate.live.config import LIVE_RESULTS
from tollgate.live.routing import RESAMPLE_SPLITS
from tollgate.results import Run


def saving(stored: list[dict], folder: Path = LIVE_RESULTS, resamples: int = A.RESAMPLES, workers: int = 5) -> dict:
    """`stored` are the rows of Gate 2B's frontiers. The ones computed here must equal them."""
    answers, bank = E.load_answers(folder), pd.read_csv(folder / "bank_scores.csv")
    ev, kept, _ = E.table(answers, bank, "eval")  # the table of Gate 2B's headline, row for row
    menus = {"claude5": F.menus()["claude5"]}
    found = F.frontiers(ev, menus, resamples=resamples, workers=workers)
    cell = {(r["workload"], r["router"], r["budget"]): r for r in found["rows"]}
    return {
        "added_after_the_results_were_known": True,
        "reads": "saving: 1 minus what the router pays over what the best mix of single arms pays for the same "
                 "quality, on the same held-out tasks. mix_needs: what the mix pays, as a share of the cost of "
                 "opus-xhigh. mix_reaches_in_splits: in how many of the 60 splits the mix reaches that quality at "
                 "any cost. The saving is the mean of those splits",
        "menu": "claude5", "tasks": kept.groupby("family").size().to_dict(), "budgets": F.FRACTIONS,
        "number": cell["pooled", "category", F.FIRST], "at_50pct": cell["pooled", "category", F.SECOND],
        "rows": found["rows"], "curves": found["curves"], "resamples": resamples,
        "splits_per_resample": RESAMPLE_SPLITS, "largest_path_difference": found["largest_path_difference"],
        "largest_difference_from_gate_2b": F.same_as_gate_2b(found, stored),
    }


def main() -> None:
    run = Run(__file__, seeds={"splits": "0..59", "bootstrap": A.SEED})
    found = saving(results.read("live/routing")["frontiers"])
    run.write("live/saving", found)
    n = found["number"]
    print(f"saving at 25%: {100 * n['saving']:.1f}% [{100 * n['saving_interval']['low']:.1f}, "
          f"{100 * n['saving_interval']['high']:.1f}], the mix needs {100 * n['mix_needs']:.1f}% of the cost of "
          f"opus-xhigh. Largest difference from Gate 2B's rows: {found['largest_difference_from_gate_2b']:.1e}")


if __name__ == "__main__":
    main()
