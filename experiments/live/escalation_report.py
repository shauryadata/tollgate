"""Gate 2C, part C: can the cheap call say when to escalate? Writes results/live/escalation.json for the menu
`claude5`, and results/live/escalation_wide.json when it is called with `wide`.

Reads only what is in git and sends nothing. docs/live/ANALYSIS-PLAN-2C.md fixes the signals, the predictors, the
controls, and the number, and was committed before this read an evaluation row. It was not a blind test: all of Gate
2B's results and three rough numbers of the reviewer were known when the plan was written. The file says so too.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate import results
from tollgate.data.splits import BANK_FIT_FRACTION, BANK_SEEDS
from tollgate.live import analysis as A
from tollgate.live import effort as F
from tollgate.live import escalation as X
from tollgate.live import evaluation as E
from tollgate.live import routing as R
from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.routing import RESAMPLE_SPLITS, WORKLOADS
from tollgate.results import Run

FILES = {"claude5": "live/escalation", "wide": "live/escalation_wide"}
KNOWN = ("Not a blind test. When the plan was written, all of Gate 2B's results for the five arms were known, and so "
         "were three rough numbers of the reviewer: accuracy of haiku-med falls with its thinking length while the "
         "cost of opus-xhigh rises with it, and a learned escalation rule on 12 splits gained nothing over the "
         "category router.")


def load(menu: str, folder: Path = LIVE_RESULTS, planned: dict[str, int] | None = None) -> dict:
    """The menu's table of first answers, the probes' signals, and the same for the tasks with a second answer."""
    public = pd.read_csv(folder / "public_tests.csv")
    if menu == "claude5":  # the table of Gate 2B's headline, row for row
        answers, bank = E.load_answers(folder), pd.read_csv(folder / "bank_scores.csv")
        names = F.menus()[menu]
        (t, kept, _), (t2, kept2, _) = (E.table(answers, bank, "eval", sample=s) for s in (0, 1))
        t, t2 = t.menu(*names), t2.menu(*names)
    else:
        answers = F.load_answers(folder)
        done = F.finished(answers, planned or load_config().run_tasks(F.MAIN))
        arms = tuple(a for a in F.WIDE if done.get(a, True))
        (t, kept, _), (t2, kept2, _) = (F.table(answers, "eval", arms, sample=s) for s in (0, 1))
    tasks = kept["task_id"].to_numpy()
    has = kept["task_id"].isin(kept2["task_id"]).to_numpy()
    t2 = t2.rows(kept2["task_id"].isin(kept["task_id"]).to_numpy())
    if not np.array_equal(t2.category, t.category[has]):
        raise ValueError("the second answers are not in the order of the first")
    S = X.signals(answers, public, tasks)
    high = np.c_[X.signals(answers, public, tasks, X.SECOND_PROBE), X.agreement(answers, public, tasks)]
    again = ((X.PROBE, 0), (X.PROBE, 1))
    return {"table": t, "S": S, "S2": high, "tasks": kept,
            "second": X.Second(has, t2, X.signals(answers, public, tasks[has], X.PROBE, 1)),
            "differ": X.agreement(answers, public, tasks[has], again) == 0}


def spread_of(values) -> dict | None:
    return A.spread(np.array(values, float))


def policies(splits: list[dict], draws: np.ndarray) -> list[dict]:
    """Every policy and control at every budget: what it delivers, and its gain over the category router and over
    the best mix. Only the primary predictor gets intervals."""
    rows = []
    for w, workload in enumerate(WORKLOADS):
        found = [s["policies"][workload] for s in splits]
        for name in found[0]:
            for b, fraction in enumerate(F.FRACTIONS):
                mine, direct, mix = (np.array([f[n][k][b] for f in found], float) for n, k in (
                    (name, "router"), ("category", "router"), (name, "mix")))
                row = {"workload": workload, "policy": name, "budget": fraction,
                       "feasible": bool(np.isfinite(mine).all() and np.isfinite(direct).all())}
                if row["feasible"]:
                    row |= {"quality": float(mine.mean()), "category": float(direct.mean()), "mix": float(mix.mean()),
                            "gain_over_category": spread_of(mine - direct), "gain_over_mix": spread_of(mine - mix)}
                    if name == X.PRIMARY:
                        d = draws[:, w, :, b]
                        row |= {"gain_over_category_interval": R.interval(d[:, 0] - d[:, 1], float(
                                    (mine - direct).mean())),
                                "gain_over_mix_interval": R.interval(d[:, 0] - d[:, 2], float((mine - mix).mean()))}
                rows.append(row)
    return rows


def fixed_prices(splits: list[dict]) -> list[dict]:
    rows = []
    for workload in WORKLOADS:
        for name in splits[0]["fixed_price"][workload]:
            for b, fraction in enumerate(F.FRACTIONS):
                found = [s["fixed_price"][workload][name][b] for s in splits]
                row = {"workload": workload, "policy": name, "budget": fraction, "feasible": all(found)}
                if row["feasible"]:
                    row |= {k: float(np.mean([f[k] for f in found])) for k in ("quality", "cost_share")}
                rows.append(row)
    return rows


def predictions(splits: list[dict]) -> dict:
    """How good the guesses are on tasks that were not fitted, as means over the splits, and the reliability table
    of "the probe is right" with the held-out tasks of all splits together."""
    out = {"options": [], "reliability": []}
    for name in splits[0]["prediction"]:
        for family in splits[0]["prediction"][name]:
            found = [s["prediction"][name][family] for s in splits]
            for j, first in enumerate(found[0]["options"]):
                row = {"predictor": name, "family": family, "option": first["option"]}
                for key in ("auc", "brier", "right", "cost_error", "cost_bias"):
                    values = [f["options"][j][key] for f in found if f["options"][j][key] is not None]
                    row[key] = float(np.mean(values)) if values else None
                out["options"].append(row)
            n, p, y = np.sum([f["reliability"] for f in found], axis=0)
            out["reliability"] += [{"predictor": name, "family": family, "from": i / X.BINS, "to": (i + 1) / X.BINS,
                                    "answers": int(n[i]), "guessed": float(p[i] / n[i]) if n[i] else None,
                                    "right": float(y[i] / n[i]) if n[i] else None} for i in range(X.BINS)]
    return out


def guarantees(splits: list[dict]) -> list[dict]:
    rows = []
    for family in splits[0]["guarantee"]:
        found = [s["guarantee"][family] for s in splits]
        some = [f for f in found if f["wrong_among_kept"] is not None]
        rows.append({"family": family, "error_allowed": X.ERROR, "confidence": X.CONFIDENCE, "splits": len(found),
                     "splits_that_keep_something": len(some), "checked_on": found[0]["checked_on"],
                     "kept": float(np.mean([f["kept"] for f in found])),
                     "kept_where_something_is_kept": float(np.mean([f["kept"] for f in some])) if some else None,
                     "wrong_among_kept": float(np.mean([f["wrong_among_kept"] for f in some])) if some else None,
                     "largest_wrong_among_kept": max((f["wrong_among_kept"] for f in some), default=None),
                     "bound_held_in_splits": int(sum(f["held"] for f in found))})
    return rows


def gains(splits: list[dict], key: str = "policies", name: str = X.PRIMARY) -> list[dict]:
    """The primary policy's gain over the category router, as mean and spread over the splits."""
    rows = []
    for workload in WORKLOADS:
        found = [s[key][workload] for s in splits]
        for b, fraction in enumerate(F.FRACTIONS):
            d = np.array([f[name]["router"][b] for f in found], float) - np.array(
                [f["category"]["router"][b] for f in found], float)
            rows.append({"workload": workload, "budget": fraction, "gain_over_category": spread_of(d),
                         **({"tasks": float(np.mean([f["tasks"] for f in found]))} if key == "second" else {})})
    return rows


def escalation(data: dict, menu: str, resamples: int = A.RESAMPLES, workers: int = 5,
               seeds: tuple[int, ...] = tuple(BANK_SEEDS), stored: list[dict] | None = None) -> dict:
    """`stored` are Gate 2B's rows for the same menu, where there are any. The category router here must equal them."""
    t, S = data["table"], data["S"]
    masks = R.split_masks(t.family, seeds)
    splits = X.score_splits(X.Setup(t, S, masks, seeds, S2=data["S2"], second=data["second"]), workers)
    draws = X.bootstrap(X.Resamples(t, S), resamples, workers)
    rows = policies(splits, draws)
    cell = {(r["workload"], r["policy"], r["budget"]): r for r in rows}
    probe = (t.names.index(X.PROBE),)
    again = np.array([X.primary(t.rows(m), S[m], t.rows(~m), S[~m], probe) for m in masks[:3]])
    here = np.array([[[s["policies"][w][n][k] for n, k in ((X.PRIMARY, "router"), ("category", "router"),
                                                           (X.PRIMARY, "mix"))] for w in WORKLOADS]
                     for s in splits[:3]], float)
    by_share = [{"share": share, **row} for share in X.SHARES for row in gains(X.score_splits(X.Setup(
        t, S, R.split_masks(t.family, seeds, share), seeds, full=False), workers))]
    by_share += [{"share": BANK_FIT_FRACTION, **row} for row in gains(splits)]
    second = data["second"]
    old = {(r["workload"], r["budget"]): r["quality"] for r in stored or [] if (
        r["menu"], r["protocol"], r["router"], r["feasible"]) == (menu, "60_splits", "category", True)}
    return {
        "known_before": KNOWN, "menu": menu, "options": list(t.names), "probe": X.PROBE, "signals": X.SIGNALS,
        "tasks": data["tasks"].groupby("family").size().to_dict(), "budgets": F.FRACTIONS,
        "primary": X.PRIMARY, "secondary": X.SECONDARY, "controls": X.CONTROLS,
        "number": cell["pooled", X.PRIMARY, F.FIRST], "at_50pct": cell["pooled", X.PRIMARY, F.SECOND],
        "policies": rows, "resamples": resamples, "splits_per_resample": RESAMPLE_SPLITS,
        "largest_difference_between_the_two_paths": float(np.nanmax(np.abs(again - here))),
        "largest_difference_from_gate_2b": max((abs(cell[w, "category", b]["quality"] - q) for (w, b), q in
                                                old.items() if b in F.FRACTIONS and cell[w, "category", b][
                                                    "feasible"]), default=None),
        "curves": [{"workload": w, "grid": A.GRID, **{name: np.mean([s["policies"][w][p][k] for s in splits], axis=0)
                                                      for name, p, k in (("escalation", X.PRIMARY, "router_curve"),
                                                                         ("category", "category", "router_curve"),
                                                                         ("mix", "category", "mix_curve"))}}
                   for w in WORKLOADS],
        "fixed_price": fixed_prices(splits), "prediction": predictions(splits), "guarantee": guarantees(splits),
        "fit_shares": sorted(by_share, key=lambda r: (r["share"], list(WORKLOADS).index(r["workload"]), r["budget"])),
        "second_sample": {"tasks_with_a_second_answer": int(second.has.sum()), "rows": gains(splits, "second",
                                                                                           "escalation")},
        "ceiling": X.ceiling(t.rows(second.has), second.table),
        "by_thinking": X.by_thinking(t, np.expm1(S[:, 0])),
        "asked_twice": X.asked_twice(t.rows(second.has), second.table, data["differ"]),
    }


def main(menu: str = "claude5") -> None:
    run = Run(__file__, seeds={"splits": "0..59", "bootstrap": A.SEED})
    found = escalation(load(menu), menu, stored=results.read("live/routing")["frontiers"])
    run.write(FILES[menu], found)
    n = found["number"]
    gain, interval = n["gain_over_category"]["mean"], n["gain_over_category_interval"]
    print(f"{menu}: the escalation router minus the category router at 25%: {100 * gain:.2f} points "
          f"[{100 * interval['low']:.2f}, {100 * interval['high']:.2f}]")


if __name__ == "__main__":
    main(*sys.argv[1:])
