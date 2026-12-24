"""The analyses of Gate 2B that solve the routing problem: docs/live/ANALYSIS-PLAN-2B.md, item by item.

Every function takes tables, so the same code runs on made-up data in the tests and in the rehearsal.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import numpy as np

from tollgate.data.splits import BANK_SEEDS
from tollgate.evaluate import frontier
from tollgate.live import routing as R
from tollgate.live.evaluation import MENUS, workloads
from tollgate.live.routing import FRACTIONS, ROUTERS, WORKLOADS, Pipeline, Question, Table
from tollgate.optim import dual
from tollgate.optim.problem import InfeasibleError, RoutingProblem

SEED = 608
RESAMPLES = 1000
GRID = np.geomspace(0.02, 1.2, 60)  # budgets of the figures, as shares of the reference's cost
SHARES = (0.02, 0.05, 0.10, 0.30, 0.50)  # of the tasks, for the learning curve
HEADLINE = Question("claude5", "category", "pooled")
FIRST, SECOND = 0.25, 0.50  # the budgets of the headline and of the number next to it
POLICIES = (*ROUTERS, "oracle")


def spread(values: np.ndarray) -> dict | None:
    """The mean over the splits and how far they scatter. None if some split cannot meet the budget."""
    v = np.array(values, float)
    if not np.isfinite(v).all():
        return None
    return {"mean": float(v.mean()), "sd": float(v.std(ddof=1)), "p5": float(np.percentile(v, 5)),
            "p95": float(np.percentile(v, 95)), "splits": len(v)}


# 60 splits, task by task, with Gate 1's functions


@dataclass(frozen=True)
class Jobs:
    """What the workers need to score one split. `masks` says which rows are fitted."""

    table: Table
    masks: np.ndarray
    menus: dict[str, tuple[tuple[str, ...], str]]
    fractions: tuple[float, ...] = FRACTIONS
    curves: tuple[str, ...] = ("claude5",)  # the menus whose whole frontier is kept, for the figures

    def score(self, job: tuple[Question, int]) -> dict:
        q, k = job
        keep, fit = R.of_workload(self.table.family, q.workload), self.masks[k]
        t = self.table.menu(*self.menus[q.menu])
        grid = GRID if q.menu in self.curves else None
        return R.score_policy(q.router, t.rows(fit & keep), t.rows(~fit & keep), q.workload, grid, self.fractions)


_jobs: Jobs | None = None


def _start(jobs: Jobs) -> None:
    global _jobs
    _jobs = jobs


def _score(job: tuple[Question, int]) -> dict:
    return _jobs.score(job)


def score_splits(t: Table, masks: np.ndarray, questions, menus=MENUS, workers: int = 5,
                 **options) -> dict[Question, list[dict]]:
    """Every question on every split. `options` are the budgets and the menus with curves, if not Gate 2B's."""
    jobs = [(q, k) for q in questions for k in range(len(masks))]
    if workers == 1:
        mine = Jobs(t, masks, menus, **options)
        found = [mine.score(j) for j in jobs]
    else:
        with ProcessPoolExecutor(workers, initializer=_start, initargs=(Jobs(t, masks, menus, **options),)) as pool:
            found = list(pool.map(_score, jobs, chunksize=8))
    out: dict[Question, list[dict]] = {q: [] for q in questions}
    for (q, _), r in zip(jobs, found, strict=True):
        out[q].append(r)
    return out


def check_paths(t: Table, masks: np.ndarray, scored: dict[Question, list[dict]], menus=MENUS,
                fractions: tuple[float, ...] = FRACTIONS, keys: tuple[str, ...] = ("router", "mix", "gain")) -> float:
    """The largest difference between the reported values and the fast sums that the bootstrap uses."""
    codes, family = R.category_codes(t)
    s, worst = R.sums(codes, family, t.Q, t.C, masks.astype(float), (~masks).astype(float)), 0.0
    for q, rows in scored.items():
        if q.router == "oracle":
            continue
        names, ref = menus[q.menu]
        fast = R.score_sums(s.menu([t.names.index(n) for n in names]), q.router, q.workload, names.index(ref),
                            fractions)
        for a, b in zip(rows, fast, strict=True):
            for k in keys:
                x, y = np.array(a[k], float), np.array(b[k], float)
                if (np.isnan(x) != np.isnan(y)).any():
                    raise ValueError(f"{q}: the two paths disagree on which budgets can be met")
                worst = max(worst, float(np.nanmax(np.abs(x - y), initial=0.0)))
    return worst


def cold_table(cal: Table, ev: Table) -> tuple[Table, np.ndarray]:
    """Both sets of tasks in one table, and which rows are the calibration tasks."""
    return R.stack(cal, ev), np.arange(len(cal.Q) + len(ev.Q)) < len(cal.Q)


def frontiers(cal: Table, ev: Table, *, menus=MENUS, resamples: int = RESAMPLES, workers: int = 5) -> dict:
    """Every workload, menu, protocol, router, and budget, with intervals, and the curves for the figures."""
    questions = [Question(m, r, w) for m in menus for r in POLICIES for w in workloads(m)]
    asked = tuple(q for q in questions if q.router != "oracle")
    masks = R.split_masks(ev.family)
    both, is_cal = cold_table(cal, ev)
    rows, curves, draws, largest = [], [], {}, 0.0
    for protocol, table, sides in (("60_splits", ev, masks), ("cold_start", both, is_cal[None])):
        scored = score_splits(table, sides, questions, menus, workers)
        largest = max(largest, check_paths(table, sides, scored, menus))
        pipeline = Pipeline(table, menus, asked, SEED, calibration=is_cal if protocol == "cold_start" else None)
        draws[protocol] = R.bootstrap(pipeline, resamples, workers)
        for q in questions:
            for b, fraction in enumerate(FRACTIONS):
                values = {k: np.array([r[k][b] for r in scored[q]], float) for k in ("router", "mix", "gain")}
                feasible = all(np.isfinite(v).all() for v in values.values())
                row = {"workload": q.workload, "menu": q.menu, "protocol": protocol, "router": q.router,
                       "budget": fraction, "feasible": feasible}
                if feasible:
                    row |= {"quality": float(values["router"].mean()), "mix": float(values["mix"].mean()),
                            "gain": float(values["gain"].mean())}
                    if protocol == "60_splits":
                        row["gain_spread"] = spread(values["gain"])
                    if q in asked:
                        row["gain_interval"] = R.interval(draws[protocol][:, asked.index(q), 2, b], row["gain"])
                rows.append(row)
            if q.menu == "claude5":
                found = {k: np.array([r[k] for r in scored[q]], float) for k in ("router_curve", "mix_curve")}
                curves.append({"workload": q.workload, "protocol": protocol, "router": q.router, "grid": GRID,
                               "mean": found["router_curve"].mean(0), "mix": found["mix_curve"].mean(0),
                               "p5": np.percentile(found["router_curve"], 5, axis=0),
                               "p95": np.percentile(found["router_curve"], 95, axis=0)})
    return {"rows": rows, "curves": curves, "draws": draws, "questions": asked, "largest_path_difference": largest}


def menu_gain(found: dict, more: str = "claude5", fewer: str = "claude3") -> list[dict]:
    """What the extra arms of a menu add at equal budget, for the category router and for the best mix."""
    cell = {(r["workload"], r["menu"], r["protocol"], r["router"], r["budget"]): r for r in found["rows"]}
    out = []
    for protocol, draws in found["draws"].items():
        for w in WORKLOADS:
            i, j = (found["questions"].index(Question(m, "category", w)) for m in (more, fewer))
            for b, fraction in enumerate(FRACTIONS):
                a, c = (cell[w, m, protocol, "category", fraction] for m in (more, fewer))
                row = {"workload": w, "protocol": protocol, "budget": fraction,
                       "feasible": a["feasible"] and c["feasible"]}
                if row["feasible"]:
                    row |= {"router_gain": a["quality"] - c["quality"], "mix_gain": a["mix"] - c["mix"],
                            "router_gain_interval": R.interval(draws[:, i, 0, b] - draws[:, j, 0, b],
                                                               a["quality"] - c["quality"]),
                            "mix_gain_interval": R.interval(draws[:, i, 1, b] - draws[:, j, 1, b],
                                                            a["mix"] - c["mix"])}
                out.append(row)
    return out


def gains_of(t: Table, questions: tuple[Question, ...], *, share: float | None = None, menus=MENUS,
             resamples: int = RESAMPLES, workers: int = 5) -> dict[Question, list[dict]]:
    """The gain at both headline budgets for some questions about one menu: mean of 60 splits, spread, interval."""
    menu, = {q.menu for q in questions}
    t, extra = t.menu(*menus[menu]), {} if share is None else {"share": share}
    masks = R.split_masks(t.family, **extra)
    scored = score_splits(t, masks, questions, menus, workers)
    draws = R.bootstrap(Pipeline(t, menus, questions, SEED, **extra), resamples, workers)
    out: dict[Question, list[dict]] = {q: [] for q in questions}
    for i, q in enumerate(questions):
        for fraction in (FIRST, SECOND):
            b = FRACTIONS.index(fraction)
            gain = spread([r["gain"][b] for r in scored[q]])
            out[q].append({"budget": fraction, "tasks": len(t.Q), "fitted_tasks": int(masks[0].sum()),
                           "gain": gain, "interval": R.interval(draws[:, i, 2, b], gain and gain["mean"])})
    return out


def headline_of(t: Table, question: Question = HEADLINE, **options) -> list[dict]:
    return gains_of(t, (question,), **options)[question]


def cold_headline(cal: Table, ev: Table, question: Question = HEADLINE, *, menus=MENUS, resamples: int = RESAMPLES,
                  workers: int = 5) -> list[dict]:
    """The same for the cold start, which has one fit and so no spread."""
    both, is_cal = cold_table(cal, ev)
    gain = score_splits(both, is_cal[None], [question], menus, 1)[question][0]["gain"]
    draws = R.bootstrap(Pipeline(both, menus, (question,), SEED, calibration=is_cal), resamples, workers)
    return [{"budget": f, "tasks": len(ev.Q), "fitted_tasks": len(cal.Q), "gain": {"mean": gain[b]},
             "interval": R.interval(draws[:, 0, 2, b], gain[b])}
            for f, b in ((f, FRACTIONS.index(f)) for f in (FIRST, SECOND))]


def precision(t: Table, order: np.ndarray, sizes: tuple[int, ...], **options) -> list[dict]:
    """How wide the headline's interval is on the first so many MMLU-Pro tasks, for the question of buying more.

    The last row is the width to expect on every MMLU-Pro task of the bank, if it goes on falling with the square root
    of their number. No gain is given for a smaller size, because the headline is the one on all tasks.
    """
    out = []
    for size in sizes:
        for row in headline_of(t.rows((t.family != "mmlu_pro") | (order < size)), HEADLINE, **options):
            out.append({"mmlu_pro_tasks": size, "budget": row["budget"], "expected": False,
                        "half_width": (row["interval"]["high"] - row["interval"]["low"]) / 2})
    every = R.FAMILY_SIZE["mmlu_pro"]
    return out + [{**r, "mmlu_pro_tasks": every, "expected": True, "half_width": r["half_width"] * float(np.sqrt(
        r["mmlu_pro_tasks"] / every))} for r in out if r["mmlu_pro_tasks"] == max(sizes)]


def learning_curve(t: Table, **options) -> list[dict]:
    """The headline when fewer or more tasks are graded, for both routers on the same splits and resamples."""
    asked = tuple(replace(HEADLINE, router=router) for router in ROUTERS)
    return [{"share": share, "router": q.router, **row} for share in SHARES
            for q, rows in gains_of(t, asked, share=share, **options).items() for row in rows]


def shuffled_control(t: Table, question: Question = HEADLINE, menus=MENUS) -> list[dict]:
    """The headline with the category labels shuffled inside each family. A gain here would come from the method."""
    masks, gains = R.split_masks(t.family), []
    names, ref = menus[question.menu]
    menu = t.menu(names, ref)
    for seed, mask in zip(BANK_SEEDS, masks, strict=True):
        rng, category = np.random.default_rng([SEED, seed]), t.category.copy()
        for f in np.unique(t.family):
            mine = np.flatnonzero(t.family == f)
            category[mine] = category[rng.permutation(mine)]
        codes, family = R.category_codes(replace(menu, category=category))
        s = R.sums(codes, family, menu.Q, menu.C, mask[None].astype(float), (~mask)[None].astype(float))
        gains.append(R.score_sums(s, question.router, question.workload, menu.ref)[0]["gain"])
    return [{"budget": f, "gain": spread(np.array(gains, float)[:, FRACTIONS.index(f)])} for f in (FIRST, SECOND)]


# One plan at one budget


def evenly(x: np.ndarray, keys: np.ndarray) -> np.ndarray:
    """Tasks of one group look alike to the router, so a group that is divided is divided at random.

    The solver would send the first tasks of the group one way and the rest the other. That has the same planned
    value, but it would make the delivered value depend on the order of the rows.
    """
    _, codes = np.unique(keys, return_inverse=True)
    n = np.bincount(codes)[:, None]
    return (np.stack([np.bincount(codes, weights=x[:, j]) for j in range(x.shape[1])], axis=1) / n)[codes]


def plan(router: str, fit: Table, score: Table, workload: str, fraction: float) -> dict | None:
    """Solve the LP on predictions at one budget, and deliver the plan on the scored tasks. None if not feasible.

    As in Gate 1's experiment 17, the budget is a share of the reference's mean cost on the fitted tasks.
    """
    w, paid = R.weights(score.family, workload)[:, None], R.weights(fit.family, workload)
    Qh, Ch = R.predict(router, fit, score)
    problem = RoutingProblem(Qh * w, Ch * w, fraction * float((fit.C[:, fit.ref] * paid).mean()), reference=score.ref)
    try:
        s = dual.solve(problem)
    except InfeasibleError:
        return None
    x = s.x if router == "oracle" else evenly(s.x, score.keys(router))

    def value(M: np.ndarray) -> float:
        return float((M * w * x).sum(1).mean())

    return {"x": x, "planned": value(Qh), "delivered": value(score.Q), "budget": problem.budget,
            "planned_cost": value(Ch), "delivered_cost": value(score.C), "price_per_dollar": s.lam_raw(problem)}


def planned_and_delivered(cal: Table, ev: Table, menu: str = "claude5", menus=MENUS,
                          fractions: tuple[float, ...] = FRACTIONS) -> tuple[list[dict], list[dict]]:
    """The optimizer's curse at every budget, and which arm the category router sends each category to."""
    masks, cal, ev = R.split_masks(ev.family), cal.menu(*menus[menu]), ev.menu(*menus[menu])
    rows, sent = [], {}
    for workload in WORKLOADS:
        keep, keep_cal = R.of_workload(ev.family, workload), R.of_workload(cal.family, workload)
        for router in ROUTERS:
            for fraction in fractions:
                pairs = [(ev.rows(m & keep), ev.rows(~m & keep)) for m in masks]
                plans = {"60_splits": [plan(router, a, b, workload, fraction) for a, b in pairs],
                         "cold_start": [plan(router, cal.rows(keep_cal), ev.rows(keep), workload, fraction)]}
                for protocol, found in plans.items():
                    row = {"workload": workload, "protocol": protocol, "router": router, "budget": fraction,
                           "feasible": all(p is not None for p in found)}
                    if row["feasible"]:
                        mean = {k: float(np.mean([p[k] for p in found])) for k in (
                            "planned", "delivered", "planned_cost", "delivered_cost", "budget")}
                        gaps = np.array([p["planned"] - p["delivered"] for p in found])
                        row |= {"planned": mean["planned"], "delivered": mean["delivered"], "gap": float(gaps.mean()),
                                "gap_spread": spread(gaps) if len(gaps) > 1 else None,
                                "overspend": mean["delivered_cost"] / mean["budget"] - 1}
                    rows.append(row)
                if (router, workload) == ("category", "pooled") and fraction in (FIRST, SECOND) and all(
                        plans["60_splits"]):
                    sent[fraction] = [{c: p["x"][b.category == c].mean(0) for c in np.unique(b.category)}
                                      for (_, b), p in zip(pairs, plans["60_splits"], strict=True)]
    picks = []
    for fraction, splits in sent.items():
        for category in np.unique(ev.category):
            shares = np.mean([s[category] for s in splits], axis=0)
            picks.append({"budget": fraction, "category": category, "arm": ev.names[int(shares.argmax())],
                          "share": float(shares.max()), "shares": dict(zip(ev.names, shares.tolist(), strict=True))})
    return rows, picks


def shadow_prices(ev: Table, menus=MENUS, menu: str = "claude5",
                  fractions: tuple[float, ...] = FRACTIONS) -> list[dict]:
    """What a little more budget buys at each budget: the LP's price for the category router, fitted on every task."""
    out = []
    for workload in WORKLOADS:
        t = ev.menu(*menus[menu])
        t = t.rows(R.of_workload(t.family, workload))
        for fraction in fractions:
            p = plan("category", t, t, workload, fraction)
            row = {"workload": workload, "budget": fraction, "feasible": p is not None}
            if p is not None:
                price = p["price_per_dollar"]
                row |= {"budget_usd_per_task": p["budget"], "points_per_dollar": 100 * price,
                        "usd_per_extra_right_answer": 1 / price if price > 0 else None}
            out.append(row)
    return out


# The oracle on one sample and on two


def mix_of_two(single: np.ndarray, budget: float) -> np.ndarray | None:
    """The best mix of single options as shares of the traffic. At most two options get any."""
    hull = frontier.upper_envelope(single)
    if budget < hull[0, 0]:
        return None
    place = [int(np.abs(single - point).sum(1).argmin()) for point in hull]
    out, budget = np.zeros(len(single)), min(budget, hull[-1, 0])
    k = int(np.searchsorted(hull[:, 0], budget, side="left"))
    if k == 0:
        out[place[0]] = 1.0
        return out
    t = (budget - hull[k - 1, 0]) / (hull[k, 0] - hull[k - 1, 0])
    out[place[k - 1]] += 1 - t
    out[place[k]] += t
    return out


def on_two_samples(first: Table, second: Table, workload: str, fraction: float) -> dict | None:
    """Build three policies on the first answers and score them on the first and on the second ones."""
    keep = R.of_workload(first.family, workload)
    a, b = first.rows(keep), second.rows(keep)
    w = R.weights(a.family, workload)[:, None]
    budget = fraction * float((a.C[:, a.ref] * w[:, 0]).mean())
    mix = mix_of_two(np.c_[(a.C * w).mean(0), (a.Q * w).mean(0)], budget)
    plans = {name: plan(name, a, a, workload, fraction) for name in ("oracle", "category")}
    if mix is None or any(p is None for p in plans.values()):
        return None
    xs = {"oracle": plans["oracle"]["x"], "category": plans["category"]["x"], "mix": np.tile(mix, (len(a.Q), 1))}
    out = {}
    for name, x in xs.items():
        q0, q1 = (float((t.Q * w * x).sum(1).mean()) for t in (a, b))
        out[name] = {"first": q0, "second": q1, "drop": q0 - q1, "second_cost_share": float(
            (b.C * w * x).sum(1).mean() / (b.C[:, b.ref] * w[:, 0]).mean())}
    return out


_pair: tuple[Table, Table, tuple[float, ...]] | None = None


def _start_pair(first: Table, second: Table, fractions: tuple[float, ...] = FRACTIONS) -> None:
    global _pair
    _pair = first, second, fractions


PARTS = ("oracle", "category", "mix")


def _two_sample_draw(number: int) -> np.ndarray:
    """(workloads, budgets, policies, [drop, gain over the mix on the second sample])"""
    first, second, fractions = _pair
    drawn = R.resample(first.family, np.random.default_rng([SEED, number]))
    a, b = first.rows(drawn), second.rows(drawn)
    out = np.full((len(WORKLOADS), len(fractions), len(PARTS), 2), np.nan)
    for i, w in enumerate(WORKLOADS):
        for j, f in enumerate(fractions):
            found = on_two_samples(a, b, w, f)
            if found:
                out[i, j] = [[found[p]["drop"], found[p]["second"] - found["mix"]["second"]] for p in PARTS]
    return out


def two_samples(first: Table, second: Table, *, resamples: int = RESAMPLES, workers: int = 5,
                fractions: tuple[float, ...] = FRACTIONS) -> list[dict]:
    """How much of the oracle was luck: built on one answer per task, scored on that answer and on another one."""
    if workers == 1:
        _start_pair(first, second, fractions)
        draws = np.array([_two_sample_draw(n) for n in range(resamples)])
    else:
        with ProcessPoolExecutor(workers, initializer=_start_pair, initargs=(first, second, fractions)) as pool:
            draws = np.array(list(pool.map(_two_sample_draw, range(resamples), chunksize=20)))
    rows = []
    for i, w in enumerate(WORKLOADS):
        for j, f in enumerate(fractions):
            found = on_two_samples(first, second, w, f)
            for k, policy in enumerate(PARTS):
                row = {"workload": w, "budget": f, "policy": policy, "feasible": found is not None}
                if found:
                    gain = found[policy]["second"] - found["mix"]["second"]
                    row |= {**found[policy], "drop_interval": R.interval(draws[:, i, j, k, 0], found[policy]["drop"]),
                            "gain_on_second": gain, "gain_on_second_interval": R.interval(draws[:, i, j, k, 1], gain)}
                rows.append(row)
    return rows

