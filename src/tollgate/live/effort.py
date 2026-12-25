"""Gate 2C, parts A and B: two more effort levels of Opus, and what a router saves at equal quality.

docs/live/ANALYSIS-PLAN-2C.md says what is computed and why. The scoring, the splits, the bootstrap, and the interval
are Gate 2B's functions, called with this gate's budgets. This module adds the arms, the menus, and the tables.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.live import analysis as A
from tollgate.live import evaluation as E
from tollgate.live import routing as R
from tollgate.live.config import LIVE_RESULTS
from tollgate.live.evaluation import CLAUDE5
from tollgate.live.report import arm_row
from tollgate.live.routing import ROUTERS, WORKLOADS, Pipeline, Question, Table

NEW_ARMS = ("opus-low", "opus-med")
WIDE = ("haiku-med", "haiku-high", "sonnet-low", "sonnet-med", "opus-low", "opus-med", "opus-xhigh")
REF = "opus-xhigh"
FRACTIONS = (0.10, 0.25, 0.50, 0.75, 1.00)  # the budgets of this gate, as shares of the cost of opus-xhigh
FIRST, SECOND = 0.25, 0.50  # the budgets of the three numbers and of the ones next to them
RUNS = ("d0", "d1", "d2")
GATES = ("2A", "2B", "2C")
MAIN = "d1"
# One model, less effort and more. Every step of every model in the wide menu.
STEPS = (("haiku-med", "haiku-high"), ("sonnet-low", "sonnet-med"), ("opus-low", "opus-med"),
         ("opus-med", "opus-xhigh"))
MARGIN = 0.01  # a new arm is "not worse by more than a point" if its interval lies above minus this
KEYS = ("router", "mix", "gain", "saving", "needed")  # what is kept of every split


def menus(arms: tuple[str, ...] = WIDE) -> dict[str, tuple[tuple[str, ...], str]]:
    """`claude5` as it is, and `wide` with the new arms that finished."""
    return {"claude5": (CLAUDE5, REF), "wide": (tuple(a for a in WIDE if a in arms), REF)}


def load_answers(folder: Path = LIVE_RESULTS) -> pd.DataFrame:
    """Gate 2B's answers and, under them, those of the new arms. Same columns, same wording."""
    return E.load_answers(folder, E.RUNS + RUNS, WIDE, GATES)


def finished(answers: pd.DataFrame, planned: dict[str, int]) -> dict[str, bool]:
    """A new arm has finished if the main run has a row for every task of both families.

    The refusal rule stops sending, so an arm that it stopped is short of rows. Such an arm leaves the wide menu.
    """
    main = answers[(answers["run"] == MAIN) & (answers["sample_index"] == 0)]
    return {arm: all(int(((main["arm"] == arm) & (main["family"] == f)).sum()) == n for f, n in planned.items())
            for arm in NEW_ARMS}


def table(answers: pd.DataFrame, split: str, arms: tuple[str, ...], *, sample: int = 0,
          without: set[str] | None = None) -> tuple[Table, pd.DataFrame, list[str]]:
    """These arms on every task of a split that all of them answered. As `evaluation.table`, without the bank."""
    asked_here = answers[(answers["split"] == split) & (answers["sample_index"] == sample)
                         & answers["arm"].isin(arms)]
    mine = asked_here[asked_here["answered"]]
    asked = E.tasks_of(split)
    asked = asked[asked["task_id"].isin(asked_here["task_id"]) & ~asked["task_id"].isin(without or set())]
    order = asked["task_id"].to_numpy()
    Q, C = (mine.pivot(index="task_id", columns="arm", values=v).reindex(index=order, columns=list(arms))
            .to_numpy(float) for v in ("quality", "list_cost_usd"))
    whole = np.isfinite(Q).all(1) & np.isfinite(C).all(1)
    kept = asked[whole]
    return (Table(tuple(arms), arms.index(REF), Q[whole], C[whole], kept["family"].to_numpy(str),
                  kept["category"].to_numpy(str)), kept, order[~whole].tolist())


def two_answers(answers: pd.DataFrame, arms: tuple[str, ...]) -> tuple[Table, Table, dict[str, int], pd.DataFrame]:
    """First and second answers of these arms, on every task of both splits that all of them answered twice."""
    parts, counts, tasks = [], {}, []
    for split in ("cal", "eval"):
        (first, a, _), (second, b, _) = (table(answers, split, arms, sample=s) for s in (0, 1))
        twice = set(a["task_id"]) & set(b["task_id"])
        parts.append([t.rows(kept["task_id"].isin(twice).to_numpy()) for t, kept in ((first, a), (second, b))])
        counts[split] = len(twice)
        tasks.append(a[a["task_id"].isin(twice)].assign(split=split))
    first, second = (R.stack(x, y) for x, y in zip(*parts, strict=True))
    return first, second, counts, pd.concat(tasks, ignore_index=True)


# Part A. One arm at a time


def refusals(answers: pd.DataFrame) -> list[dict]:
    """How often each new arm was refused, per run and family. A refusal scores 0 and is never asked again."""
    mine = answers[answers["arm"].isin(NEW_ARMS) & answers["answered"]]
    return [{"arm": arm, "run": run, "family": family, "answers": len(g),
             "refused": int((g["outcome"] == "refused").sum()), "cut_off": int((g["outcome"] == "truncated").sum())}
            for (arm, run, family), g in mine.groupby(["arm", "run", "family"], sort=True)]


def calibration(answers: pd.DataFrame) -> list[dict]:
    """The new arms on the calibration tasks, as Gate 2B's report has it for its five arms."""
    first = answers[(answers["split"] == "cal") & (answers["sample_index"] == 0)]
    return [{"arm": arm, "family": family, **arm_row(g)} for arm in NEW_ARMS for family in R.FAMILY_SIZE
            if len(g := first[(first["arm"] == arm) & (first["family"] == family)])]


def arms_table(t: Table, kept: pd.DataFrame, answers: pd.DataFrame) -> list[dict]:
    """Every arm in each family and pooled: quality, both costs, thinking, cut-offs, and refusals."""
    first = answers[(answers["split"] == "eval") & (answers["sample_index"] == 0)].set_index(["arm", "task_id"])
    out = []
    for workload in WORKLOADS:
        keep = R.of_workload(t.family, workload)
        rows, ids = t.rows(keep), kept["task_id"].to_numpy()[keep]
        w = R.weights(rows.family, workload)
        cost = (rows.C * w[:, None]).mean(0)
        for j, name in enumerate(t.names):
            mine = first.loc[name].loc[ids]
            means = {}
            for c in ("billed_cost_usd", "input_tokens", "output_tokens", "thinking_tokens"):
                # A refused answer reports no count of thinking tokens. The mean is over the answers that report
                # one, as in Gate 2B's table.
                values = mine[c].to_numpy(float)
                known = ~np.isnan(values)
                means[c] = float(np.average(values[known], weights=w[known])) if known.any() else None
            out.append({"workload": workload, "arm": name, "quality": E.weighted_share(rows.Q[:, j], w),
                        "list_cost_usd": float(cost[j]), "cost_share_of_reference": float(cost[j] / cost[t.ref]),
                        **means,
                        "thought": E.weighted_share((mine["thinking_tokens"].to_numpy() > 0).astype(float), w),
                        **{k: E.weighted_share((mine["outcome"].to_numpy() == v).astype(float), w) for k, v in (
                            ("cut_off", "truncated"), ("refused", "refused"), ("unreadable", "unparsed"))}})
    return out


def difference(t: Table, less: str, more: str, workload: str, resamples: int = A.RESAMPLES) -> dict:
    """Quality of `more` minus quality of `less` on the same tasks, with a task bootstrap, and what it costs.

    Tasks are drawn with replacement inside each family, as in every other interval of this project.
    """
    rows = t.rows(R.of_workload(t.family, workload))
    w = R.weights(rows.family, workload)
    i, j = rows.names.index(less), rows.names.index(more)
    d = (rows.Q[:, j] - rows.Q[:, i]) * w
    estimate = float(d.mean())
    draws = np.array([d[R.resample(rows.family, np.random.default_rng([A.SEED, n]))].mean()
                      for n in range(resamples)])
    cost = (rows.C * w[:, None]).mean(0)
    added = float(cost[j] - cost[i])
    return {"workload": workload, "from": less, "to": more, "tasks": len(d), "difference": estimate,
            "interval": R.interval(draws, estimate), "better": int((d > 0).sum()), "worse": int((d < 0).sum()),
            "cost_ratio": float(cost[j] / cost[i]), "added_cost_usd": added,
            # What one more right answer costs if every task takes the step. None if the step buys none.
            "usd_per_extra_right_answer": added / estimate if estimate > 0 and added > 0 else None}


def against_reference(t: Table, resamples: int = A.RESAMPLES) -> list[dict]:
    """Each new arm against opus-xhigh on the same tasks. The margin was fixed at one point before the answers."""
    out = []
    for arm in (a for a in NEW_ARMS if a in t.names):
        for workload in WORKLOADS:
            row = difference(t, REF, arm, workload, resamples)
            low, high = row["interval"]["low"], row["interval"]["high"]
            out.append({**row, "arm": arm, "margin": MARGIN, "interval_excludes_zero": bool(low > 0 or high < 0),
                        "interval_above_minus_margin": bool(low > -MARGIN)})
    return out


def effort_steps(t: Table, resamples: int = A.RESAMPLES) -> list[dict]:
    """Every effort step of every model in the table: what it adds, what it costs, and the price of one more right
    answer. The shadow prices of the budgets are the other half of the comparison."""
    return [difference(t, less, more, workload, resamples) for less, more in STEPS
            if less in t.names and more in t.names for workload in WORKLOADS]


# Parts A and B. Frontiers of both menus, with the saving at equal quality


def frontiers(ev: Table, menus: dict, *, resamples: int = A.RESAMPLES, workers: int = 5) -> dict:
    """Every workload, menu, router, and budget on 60 splits, with intervals, and the curves for the figures.

    A row has the gain in points at equal cost, which is Gate 2B's number, and the saving in cost at equal quality,
    which is the same pair of frontiers read the other way.
    """
    questions = [Question(m, r, w) for m in menus for r in A.POLICIES for w in WORKLOADS]
    asked = tuple(q for q in questions if q.router != "oracle")
    masks = R.split_masks(ev.family)
    scored = A.score_splits(ev, masks, questions, menus, workers, fractions=FRACTIONS, curves=tuple(menus))
    largest = A.check_paths(ev, masks, scored, menus, FRACTIONS, KEYS)
    draws = R.bootstrap(Pipeline(ev, menus, asked, A.SEED, fractions=FRACTIONS, keys=KEYS), resamples, workers)
    rows, curves = [], []
    for q in questions:
        for b, fraction in enumerate(FRACTIONS):
            values = {k: np.array([r[k][b] for r in scored[q]], float) for k in KEYS}
            feasible = all(np.isfinite(values[k]).all() for k in ("router", "mix", "gain"))
            row = {"workload": q.workload, "menu": q.menu, "router": q.router, "budget": fraction,
                   "feasible": feasible}
            if feasible:
                reached = np.isfinite(values["saving"])
                row |= {"quality": float(values["router"].mean()), "mix": float(values["mix"].mean()),
                        "gain": float(values["gain"].mean()), "gain_spread": A.spread(values["gain"]),
                        "splits": len(reached), "mix_reaches_in_splits": int(reached.sum())}
                if reached.any():
                    row |= {"saving": float(values["saving"][reached].mean()),
                            "mix_needs": float(values["needed"][reached].mean()),
                            "saving_spread": A.spread(values["saving"][reached]) if reached.sum() > 1 else None}
                if q in asked:
                    i = asked.index(q)
                    row["gain_interval"] = R.interval(draws[:, i, KEYS.index("gain"), b], row["gain"])
                    if reached.any():
                        row["saving_interval"] = R.interval(draws[:, i, KEYS.index("saving"), b], row["saving"])
            rows.append(row)
        found = {k: np.array([r[k] for r in scored[q]], float) for k in ("router_curve", "mix_curve")}
        curves.append({"workload": q.workload, "menu": q.menu, "router": q.router, "grid": A.GRID,
                       "mean": found["router_curve"].mean(0), "mix": found["mix_curve"].mean(0),
                       "p5": np.percentile(found["router_curve"], 5, axis=0),
                       "p95": np.percentile(found["router_curve"], 95, axis=0)})
    return {"rows": rows, "curves": curves, "draws": draws, "questions": asked, "largest_path_difference": largest}


def menu_difference(found: dict, more: str = "wide", fewer: str = "claude5") -> list[dict]:
    """What the new arms add at equal budget: the best mix, and each router, on the wide menu minus the same on
    `claude5`. Both menus are scored on the same tasks, splits, and resamples.

    The best mix is chosen with hindsight on the scored side, as in Gate 2B. A larger menu can therefore never lower
    it, so this difference is zero or more by construction. Its size and its interval are what is reported.
    """
    cell = {(r["workload"], r["menu"], r["router"], r["budget"]): r for r in found["rows"]}
    asked, draws, out = found["questions"], found["draws"], []
    for w in WORKLOADS:
        for b, fraction in enumerate(FRACTIONS):
            row = {"workload": w, "budget": fraction}
            for name, router, key in (("mix", "category", "mix"), *((r, r, "quality") for r in ROUTERS)):
                a, c = (cell[w, m, router, fraction] for m in (more, fewer))
                if not (a["feasible"] and c["feasible"]):
                    continue
                i, j = (asked.index(Question(m, router, w)) for m in (more, fewer))
                k = KEYS.index("mix" if key == "mix" else "router")
                row |= {f"{name}_difference": a[key] - c[key],
                        f"{name}_interval": R.interval(draws[:, i, k, b] - draws[:, j, k, b], a[key] - c[key])}
            out.append(row)
    return out


def same_as_gate_2b(found: dict, stored: list[dict]) -> float:
    """The largest difference between this gate's `claude5` rows and the ones Gate 2B stored, where both exist.

    Part B reads its saving off the frontiers that gave Gate 2B's gain. This shows that they are the same ones.
    """
    old = {(r["workload"], r["router"], r["budget"]): r for r in stored
           if r["menu"] == "claude5" and r["protocol"] == "60_splits" and r["feasible"]}
    worst = 0.0
    for r in found["rows"]:
        key = (r["workload"], r["router"], r["budget"])
        if r["menu"] == "claude5" and r["feasible"] and key in old:
            worst = max(worst, *(abs(r[k] - old[key][k]) for k in ("quality", "mix", "gain")))
            if "gain_interval" in r and "gain_interval" in old[key]:  # the same resamples give the same interval
                worst = max(worst, *(abs(r["gain_interval"][k] - old[key]["gain_interval"][k])
                                     for k in ("low", "high")))
    return worst
