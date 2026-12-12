"""Step 4.2. Weak and strong duality on the 3,000-query RouterBench instances.

Weak duality: phi(lam) >= f* for every price lam >= 0, checked on a grid of prices.
Strong duality: phi(lam*) = f* at the optimal price.
Also checks that phi is convex on a uniform grid, and stores phi curves for the figure.
Writes results/duality.json.
"""

import numpy as np

from tollgate.evaluate import instances
from tollgate.optim import dual, lp
from tollgate.results import Run

N, FRACTIONS = 3000, (0.02, 0.05, 0.10, 0.25)
LOG_GRID = np.concatenate([[0.0], np.geomspace(1e-4, 1e4, 800)])
CURVE_POINTS = 301

run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})
rows, curves = [], []
for kind in instances.KINDS:
    for frac in FRACTIONS:
        p = instances.problem(N, frac, kind)
        h, d = lp.solve_highs(p), dual.solve(p)
        f = h.objective
        near = h.lam * (1 + np.concatenate([-np.logspace(-1, -12, 12), np.logspace(-12, -1, 12)]))
        grid = np.unique(np.concatenate([LOG_GRID, near[near >= 0]]))
        excess = np.array([dual.phi(p.Q, p.Cn, p.b, lam) for lam in grid]) - f
        top = max(3 * h.lam, 1.0)
        lin = np.linspace(0, top, CURVE_POINTS)
        phis = np.array([dual.phi(p.Q, p.Cn, p.b, lam) for lam in lin])
        second_diff = phis[2:] - 2 * phis[1:-1] + phis[:-2]
        rows.append({
            "kind": kind, "budget_fraction": frac, "f_star": f, "price_highs": h.lam, "price_bisection": d.lam,
            "price_highs_raw": h.lam_raw(p), "grid_points": len(grid),
            "weak_min_phi_minus_f": float(excess.min()),
            "weak_holds": bool(excess.min() >= -1e-12),
            "strong_phi_at_highs_price_minus_f": dual.phi(p.Q, p.Cn, p.b, h.lam) - f,
            "strong_phi_at_bisection_price_minus_f": dual.phi(p.Q, p.Cn, p.b, d.lam) - f,
            "grid_argmin_price": float(grid[excess.argmin()]),
            "convex_min_second_difference": float(second_diff.min()),
        })
        curves.append({"kind": kind, "budget_fraction": frac, "price": lin, "phi": phis, "f_star": f,
                       "price_star": h.lam, "unit_dollars": p.unit})
        strong = rows[-1]["strong_phi_at_highs_price_minus_f"]
        print(f"{kind:9s} b={frac:.2f} min(phi-f)={excess.min():+.2e} phi(lam*)-f={strong:+.1e}"
              f" convex {second_diff.min():+.1e}")

summary = {
    "weak_duality_holds_everywhere": all(r["weak_holds"] for r in rows),
    "max_abs_strong_gap": max(max(abs(r["strong_phi_at_highs_price_minus_f"]),
                                  abs(r["strong_phi_at_bisection_price_minus_f"])) for r in rows),
    "min_second_difference": min(r["convex_min_second_difference"] for r in rows),
    "prices_checked_per_instance": len(LOG_GRID) + 24,
}
print(summary)
run.write("duality", {
    "description": "Step 4.2: phi(lam) - f* on a grid of prices (weak duality) and at the optimal price (strong "
                   "duality). Prices in normalized units. Curves are phi on a uniform grid from 0 to "
                   "max(3 lam*, 1), for the figure.",
    "n": N, "summary": summary, "rows": rows, "curves": curves,
})
