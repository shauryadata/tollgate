"""Step 4.1. Solver agreement on held-out RouterBench instances.

HiGHS, CVXPY with Clarabel, bisection on the dual, and the projected subgradient method (both step
rules) on subsamples of 200, 1,000 and 3,000 queries at budget fractions 2%, 5%, 10% and 25%.
Two kinds of instance: oracle (true quality and cost) and task-mean (quality and cost predicted by
task type, so whole blocks of queries tie at the price).

A price can be optimal without being unique (at a kink of the optimal-quality curve), so each
solver's price is also judged by phi(price) - f*, which is zero exactly when the price is optimal.
Writes results/solver_agreement.json.
"""

import time

import numpy as np

from tollgate.evaluate import instances
from tollgate.optim import dual, kkt, lp
from tollgate.optim.subgradient import projected_subgradient, step_scale
from tollgate.results import Run

SIZES = (200, 1000, 3000)
FRACTIONS = (0.02, 0.05, 0.10, 0.25)
POLYAK_ITERS, DIMINISHING_ITERS = 400, 2000
KKT_TOL = 1e-6

run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})
rows = []
for kind in instances.KINDS:
    for n in SIZES:
        for frac in FRACTIONS:
            p = instances.problem(n, frac, kind)
            f_star = None
            row = {"kind": kind, "n": n, "budget_fraction": frac, "unit_dollars": p.unit, "solvers": {}}
            for name, solve in (("highs", lp.solve_highs), ("clarabel", lp.solve_cvxpy), ("bisection", dual.solve)):
                s = solve(p)
                rep = kkt.check(p, s, tol=KKT_TOL)
                f_star = s.objective if name == "highs" else f_star
                row["solvers"][name] = {
                    "objective": s.objective, "price": s.lam, "price_raw": s.lam_raw(p), "seconds": s.seconds,
                    "kkt_passed": rep.passed, "kkt_worst": list(rep.worst()),
                    "split_queries": len(s.split_queries(1e-6)),
                    "phi_at_price_minus_f": dual.phi(p.Q, p.Cn, p.b, s.lam) - f_star,
                }
            for name, rule, iters, a in (("subgradient_polyak", "polyak", POLYAK_ITERS, None),
                                         ("subgradient_diminishing", "diminishing", DIMINISHING_ITERS,
                                          step_scale(p.Q, p.Cn, p.b)["a"])):
                t0 = time.perf_counter()
                hist = projected_subgradient(p.Q, p.Cn, p.b, iters, rule, a=a or 1.0, phi_star=f_star)
                seconds = time.perf_counter() - t0
                k = int(np.argmin(hist.phi))
                row["solvers"][name] = {
                    "objective": float(hist.best[-1]), "price": float(hist.lam[k]),
                    "price_raw": p.price_raw(float(hist.lam[k])), "seconds": seconds, "iterations": iters,
                    "step_a": a, "iterations_to_1e-6": hist.iterations_to(f_star, 1e-6),
                    "iterations_to_1e-9": hist.iterations_to(f_star, 1e-9),
                    "phi_at_price_minus_f": float(hist.best[-1]) - f_star,
                }
            ref = row["solvers"]["highs"]
            for s in row["solvers"].values():
                s["objective_minus_highs"] = s["objective"] - ref["objective"]
                s["price_minus_highs"] = s["price"] - ref["price"]
                s["price_rel_diff"] = (abs(s["price"] - ref["price"]) / ref["price"]) if ref["price"] > 1e-9 else None
            row["budget_binds"] = ref["price"] > 1e-9
            rows.append(row)
            print(f"{kind:9s} n={n:5d} b={frac:.2f} f*={f_star:.6f} price={ref['price']:.6g} "
                  + " ".join(f"{k}:{v['objective_minus_highs']:+.1e}/{v['price_minus_highs']:+.1e}"
                             for k, v in row["solvers"].items() if k != "highs"))


def worst(name: str, key: str, binding_only: bool = False) -> float:
    vals = [abs(r["solvers"][name][key]) for r in rows
            if r["solvers"][name][key] is not None and (r["budget_binds"] or not binding_only)]
    return max(vals) if vals else None


summary = {}
for name in ("clarabel", "bisection", "subgradient_polyak", "subgradient_diminishing"):
    summary[name] = {
        "max_abs_objective_minus_highs": worst(name, "objective_minus_highs"),
        "max_abs_price_minus_highs": worst(name, "price_minus_highs"),
        "max_price_rel_diff_binding": worst(name, "price_rel_diff", binding_only=True),
        "max_phi_at_price_minus_f": worst(name, "phi_at_price_minus_f"),
    }
summary["all_lp_solutions_pass_kkt"] = all(r["solvers"][s]["kkt_passed"] for r in rows
                                           for s in ("highs", "clarabel", "bisection"))
summary["max_split_queries_highs"] = max(r["solvers"]["highs"]["split_queries"] for r in rows)
summary["max_split_queries_bisection"] = max(r["solvers"]["bisection"]["split_queries"] for r in rows)
summary["instances"] = len(rows)
summary["instances_where_budget_binds"] = sum(r["budget_binds"] for r in rows)
print(summary)
run.write("solver_agreement", {
    "description": "Step 4.1: four solution methods on the same instances. Differences are against HiGHS. "
                   "Prices are in normalized units (quality per unit of GPT-4's mean cost) unless named _raw "
                   "(quality per dollar of mean budget). The Polyak step uses f* from HiGHS, the diminishing "
                   "step uses a = R / G from the data alone.",
    "sizes": SIZES, "budget_fractions": FRACTIONS, "kkt_tol": KKT_TOL,
    "iterations": {"polyak": POLYAK_ITERS, "diminishing": DIMINISHING_ITERS},
    "summary": summary, "rows": rows,
})
