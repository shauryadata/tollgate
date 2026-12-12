"""Step 4.6. Solve time as the number of queries grows, from 500 to all 10,950 held-out queries.

Times the full call of each method (matrix construction included): HiGHS, CVXPY with Clarabel, the
exact dual solve (bisection plus filling the tied queries), and the pure dual rule (bisection only).
Median of repeated runs. Budget fractions 2% and 5% on the oracle instance, where the budget binds.
Writes results/scaling.json.
"""

import time

import numpy as np

from tollgate.evaluate import instances
from tollgate.optim import dual, lp
from tollgate.results import Run

SIZES = (500, 1000, 2000, 4000, 8000, 10950)
FRACTIONS = (0.02, 0.05)
REPEATS = 3
KIND = "oracle"

run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})
METHODS = {
    "highs": lambda p: lp.solve_highs(p).objective,
    "clarabel": lambda p: lp.solve_cvxpy(p).objective,
    "dual_exact": lambda p: dual.solve(p).objective,
    "dual_rule": lambda p: p.objective(np.eye(p.M)[dual.rule_plan(p)]),
}
rows = []
for frac in FRACTIONS:
    for n in SIZES:
        p = instances.problem(n, frac, KIND)
        row = {"n": n, "budget_fraction": frac, "variables": n * p.M}
        for name, fn in METHODS.items():
            times, value = [], None
            for _ in range(REPEATS):
                t0 = time.perf_counter()
                value = fn(p)
                times.append(time.perf_counter() - t0)
            row[name] = {"median_seconds": float(np.median(times)), "min_seconds": float(min(times)),
                         "objective": value}
        row["highs_over_dual_exact"] = row["highs"]["median_seconds"] / row["dual_exact"]["median_seconds"]
        row["max_abs_objective_diff_lp_methods"] = max(abs(row[m]["objective"] - row["highs"]["objective"])
                                                       for m in ("clarabel", "dual_exact"))
        rows.append(row)
        print(f"b={frac:.2f} n={n:6d} " + " ".join(f"{m} {row[m]['median_seconds']:.4f}s" for m in METHODS)
              + f"  LP/dual {row['highs_over_dual_exact']:.0f}x")

summary = {
    "largest_n": SIZES[-1],
    "highs_seconds_at_largest": {str(f): next(r["highs"]["median_seconds"] for r in rows
                                              if r["n"] == SIZES[-1] and r["budget_fraction"] == f) for f in FRACTIONS},
    "dual_exact_seconds_at_largest": {str(f): next(r["dual_exact"]["median_seconds"] for r in rows
                                                   if r["n"] == SIZES[-1] and r["budget_fraction"] == f)
                                      for f in FRACTIONS},
    "speedup_range": [min(r["highs_over_dual_exact"] for r in rows), max(r["highs_over_dual_exact"] for r in rows)],
    "max_abs_objective_diff": max(r["max_abs_objective_diff_lp_methods"] for r in rows),
    # Slope of log time against log n over all sizes: about 1 means linear growth, about 2 quadratic.
    "growth_exponent": {
        f"{m}_{frac}": float(np.polyfit(np.log([r["n"] for r in rows if r["budget_fraction"] == frac]),
                                        np.log([r[m]["median_seconds"] for r in rows if r["budget_fraction"] == frac]),
                                        1)[0])
        for m in METHODS for frac in FRACTIONS},
}
print(summary)
run.write("scaling", {
    "description": "Step 4.6: wall-clock seconds per full solve (median of repeats) on this machine. The dual "
                   "rule's objective is lower than the LP's by at most a few queries (see brute_force.json).",
    "kind": KIND, "sizes": SIZES, "budget_fractions": FRACTIONS, "repeats": REPEATS, "summary": summary, "rows": rows,
})
