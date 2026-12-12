"""Stretch. A log-barrier interior-point method, written by hand, against the other solvers.

Instance: 50 held-out RouterBench queries (subsample seed 608, as elsewhere) and four models, Mistral 7B,
Yi 34B, GPT-3.5 and GPT-4, with task-type predictions of quality and cost. The budget is 25% of GPT-4's
mean cost on these queries. The instance is small on purpose: the point is to watch the central path.

barrier.solve follows the central path x*(t) for t = m, 10 m, 100 m, ... until the gap bound m / t
reaches 1e-7. At each centre the run records the objective, the price estimate lam(t) = 1 / (t s) and
phi(lam(t)), and checks f(x*(t)) <= f* <= phi(lam(t)) <= f(x*(t)) + m / t, with f* from HiGHS. Clarabel
and bisection on the dual solve the same instance.

Two further checks.
1. In an LP the primal gap at a centre tends to k / t, where k counts the inequalities whose variable
   vanishes at the optimum: every x_ij that goes to 0, plus the budget slack when the budget binds. The
   run counts them at the last centre and compares k / m with the gap divided by its bound.
2. Past the default stopping point the path runs into the limits of double precision (see
   barrier.solve). Three instances run on to a gap bound of 1e-11 to record where that happens.
Writes results/interior_point.json.
"""

import numpy as np

from tollgate.evaluate import instances
from tollgate.optim import barrier, dual, lp
from tollgate.optim.problem import RoutingProblem
from tollgate.results import Run

N_QUERIES, KIND, FRACTION = 50, "task-mean", 0.25
MODELS = ("mistral-7b-chat", "Yi-34B-Chat", "gpt-3.5-turbo-1106", "gpt-4-1106-preview")
LIMIT_EPS = 1e-11
LIMIT_CASES = (("task-mean", 0.10), ("task-mean", 0.25), ("oracle", 0.05))
TOL = 1e-12  # rounding allowance when comparing objectives that are about 0.7


def build(kind: str, fraction: float) -> RoutingProblem:
    names = instances.routerbench_test()["names"]
    cols = [names.index(m) for m in MODELS]
    Q, C = instances.matrices(N_QUERIES, kind)
    return RoutingProblem.from_fraction(Q[:, cols], C[:, cols], fraction, reference=len(MODELS) - 1,
                                        names=MODELS)


def centre_rows(p: RoutingProblem, path, f_star: float, price_star: float) -> list[dict]:
    rows = []
    for c in path:
        phi = dual.phi(p.Q, p.Cn, p.b, c.price)
        gap = f_star - c.objective
        rows.append({
            "t": c.t, "gap_bound": c.gap_bound, "objective": c.objective, "gap": gap,
            "gap_over_bound": gap / c.gap_bound, "price": c.price, "price_raw": p.price_raw(c.price),
            "price_rel_err": c.price / price_star - 1, "phi_at_price": phi, "phi_minus_f_star": phi - f_star,
            "slack": c.slack, "newton_steps": c.newton_steps, "centred": c.centred,
            "gap_within_bound": -TOL <= gap <= c.gap_bound,
            "sandwich_holds": f_star - TOL <= phi <= c.objective + c.gap_bound + TOL,
        })
    return rows


def vanishing(x: np.ndarray, t: float, budget_binds: bool) -> dict:
    """Variables that tend to 0 have x t near 1 / (reduced cost), the others grow like t. Split at the widest
    gap of x t on a log scale, and report both sides of the gap so the split can be checked."""
    xt = np.sort((x * t).ravel())
    cut = int(np.argmax(np.diff(np.log(xt)))) + 1
    positive = x * t >= xt[cut]
    return {"x_entries": int(x.size), "vanishing_x": cut, "budget_slack_vanishes": budget_binds,
            "count": cut + int(budget_binds), "largest_vanishing_x_times_t": float(xt[cut - 1]),
            "smallest_other_x_times_t": float(xt[cut]),
            "queries_with_two_positive_shares": int((positive.sum(1) >= 2).sum())}


run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})
p = build(KIND, FRACTION)
h, cl, bi = lp.solve_highs(p), lp.solve_cvxpy(p), dual.solve(p)
res = barrier.solve(p)
f_star, price_star = h.objective, h.lam
path = centre_rows(p, res.path, f_star, price_star)
last = res.path[-1]
m = res.solution.info["m"]
v = vanishing(res.solution.x, last.t, price_star > 1e-9)

solvers = {}
for name, s in (("highs", h), ("clarabel", cl), ("bisection", bi), ("barrier", res.solution)):
    solvers[name] = {"objective": s.objective, "objective_minus_highs": s.objective - f_star, "price": s.lam,
                     "price_raw": s.lam_raw(p), "price_rel_diff": abs(s.lam - price_star) / price_star,
                     "seconds": s.seconds}
solvers["bisection"]["split_queries"] = len(bi.split_queries(1e-6))
summary = {
    "f_star": f_star, "price_star": price_star, "price_star_raw": h.lam_raw(p),
    "centres": len(path), "newton_steps_total": res.solution.info["newton_steps"],
    "final_gap_bound": last.gap_bound, "final_gap": path[-1]["gap"],
    "final_gap_over_bound": path[-1]["gap_over_bound"],
    "every_centre_centred": all(r["centred"] for r in path),
    "every_gap_within_bound": all(r["gap_within_bound"] for r in path),
    "every_sandwich_holds": all(r["sandwich_holds"] for r in path),
    "barrier_objective_minus_highs": solvers["barrier"]["objective_minus_highs"],
    "barrier_price_rel_diff": solvers["barrier"]["price_rel_diff"],
    "max_abs_objective_minus_highs_other_solvers": max(abs(solvers[k]["objective_minus_highs"])
                                                       for k in ("clarabel", "bisection")),
    "vanishing": v, "predicted_gap_over_bound": v["count"] / m,
    "max_row_residual": res.solution.info["max_row_residual"], "min_share": float(res.solution.x.min()),
    "budget_used_over_budget": res.solution.mean_cost / p.budget,
}
print({k: summary[k] for k in ("final_gap_bound", "final_gap_over_bound", "predicted_gap_over_bound",
                               "barrier_price_rel_diff", "every_sandwich_holds")})

limits = []
for kind, frac in LIMIT_CASES:
    q = build(kind, frac)
    hq = lp.solve_highs(q)
    if hq.lam <= 1e-9:
        raise RuntimeError(f"{kind} at {frac:.0%}: the budget does not bind, so there is no price to follow")
    rows = centre_rows(q, barrier.solve(q, eps=LIMIT_EPS).path, hq.objective, hq.lam)
    good = [r["centred"] and r["gap_within_bound"] and r["sandwich_holds"] for r in rows]
    k = good.index(False) if False in good else len(good)
    limits.append({
        "kind": kind, "budget_fraction": frac, "price_star": hq.lam,
        "accurate_down_to_gap_bound": rows[k - 1]["gap_bound"] if k else None,
        "first_failure_gap_bound": rows[k]["gap_bound"] if k < len(rows) else None,
        "centres": [{key: r[key] for key in ("gap_bound", "centred", "gap_over_bound", "price_rel_err",
                                             "gap_within_bound", "sandwich_holds", "newton_steps")} for r in rows],
    })
    print(f"{kind} {frac:.0%}: accurate down to {limits[-1]['accurate_down_to_gap_bound']:.0e}, "
          f"first failure at {limits[-1]['first_failure_gap_bound']}")
summary["accurate_down_to_gap_bound_worst"] = max(r["accurate_down_to_gap_bound"] for r in limits)
summary["default_eps"] = barrier.EPS

run.write("interior_point", {
    "description": "Stretch: a log-barrier interior-point method written by hand (src/tollgate/optim/barrier.py) "
                   "on 50 held-out queries and 4 models, budget 25% of GPT-4's mean cost, task-type predictions. "
                   "f* and price_star are HiGHS's. Prices are in normalized units unless named _raw. path has one "
                   "row per centre: gap is f* minus the centre's objective, gap_bound is m / t, phi_at_price is "
                   "the dual function at the price estimate 1 / (t s). sandwich_holds checks "
                   "f* <= phi(price) <= objective + gap_bound. vanishing counts the inequalities whose variable "
                   "tends to 0, whose share k / m the gap over its bound should approach. limits runs three "
                   "instances on to a gap bound of 1e-11 and records the smallest bound down to which every "
                   "centre is centred and passes both checks.",
    "n_queries": N_QUERIES, "models": list(MODELS), "kind": KIND, "budget_fraction": FRACTION,
    "m_inequalities": m, "mu": res.solution.info["mu"], "unit_dollars": p.unit,
    "distinct_queries": len({tuple(r) for r in np.c_[p.Q, p.C]}),
    "summary": summary, "solvers": solvers, "path": path, "limits": limits,
})
