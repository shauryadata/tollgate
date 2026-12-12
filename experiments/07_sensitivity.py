"""Step 4.5. The shadow price is the slope of the optimal-quality curve.

f*(b) is concave and piecewise linear in the budget b. Where it is differentiable, the finite-difference
slope (f*(b + h) - f*(b - h)) / 2h equals the budget's shadow price once h is small enough to stay on
one linear piece. At a kink (a budget that buys a one-model-per-query plan exactly, no split query)
the left slope is larger than the right slope, and every price between them is optimal.
Also stores f*(b) and the price over a grid of budgets for the figure.
Writes results/sensitivity.json.
"""

import numpy as np

from tollgate.evaluate import instances
from tollgate.optim import dual, kkt, lp
from tollgate.optim.problem import RoutingProblem
from tollgate.results import Run

N = 3000
FRACTIONS = (0.02, 0.05, 0.10, 0.25)
REL_STEPS = [10.0 ** -k for k in range(1, 11)]
CURVE = np.geomspace(0.004, 0.30, 90)

run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})


def f_star(base: RoutingProblem, b: float) -> float:
    return dual.solve(RoutingProblem(base.Q, base.C, b * base.unit, reference=base.reference, unit=base.unit)).objective


smooth, kinks, curves = [], [], []
for kind in instances.KINDS:
    for frac in FRACTIONS:
        p = instances.problem(N, frac, kind)
        h = lp.solve_highs(p)
        steps = []
        for r in REL_STEPS:
            dh = r * p.b
            fp, fm = f_star(p, p.b + dh), f_star(p, p.b - dh)
            steps.append({"rel_step": r, "central": (fp - fm) / (2 * dh)})
        best = min(steps, key=lambda s: abs(s["central"] - h.lam))
        rel_err = abs(best["central"] - h.lam) / h.lam if h.lam > 0 else abs(best["central"])
        smooth.append({"kind": kind, "budget_fraction": frac, "price_highs": h.lam, "price_highs_raw": h.lam_raw(p),
                       "steps": steps, "closest_rel_step": best["rel_step"], "closest_rel_error": rel_err})
        print(f"{kind:9s} b={frac:.2f} price {h.lam:.6g}  FD by step: "
              + " ".join(f"{s['central']:.5g}" for s in steps[::2]) + f"  best rel err {rel_err:.1e}")

        # A kink near this budget: the cost of the rule's plan just above the price.
        if h.lam > 0:
            a = dual.assign(p.Q, p.Cn, h.lam * (1 + 1e-6))
            b_k = dual.plan_cost(p.Cn, a)
            pk = RoutingProblem(p.Q, p.C, b_k * p.unit, reference=p.reference, unit=p.unit)
            hk, dk = lp.solve_highs(pk), dual.solve(pk)
            dh = 1e-9 * b_k
            f0 = f_star(p, b_k)
            left, right = (f0 - f_star(p, b_k - dh)) / dh, (f_star(p, b_k + dh) - f0) / dh
            tol = 1e-6 * max(left, 1.0)
            kinks.append({"kind": kind, "near_budget_fraction": frac, "kink_budget": b_k, "left_slope": left,
                          "right_slope": right, "price_highs": hk.lam, "price_bisection": dk.lam,
                          "highs_in_interval": bool(right - tol <= hk.lam <= left + tol),
                          "bisection_in_interval": bool(right - tol <= dk.lam <= left + tol),
                          "both_pass_kkt": kkt.check(pk, hk).passed and kkt.check(pk, dk).passed})
            print(f"   kink at b={b_k:.6f}: right {right:.5g} <= highs {hk.lam:.5g}, "
                  f"bisection {dk.lam:.5g} <= left {left:.5g}")

    base = instances.problem(N, 0.05, kind)
    pts = []
    for b in CURVE:
        if b * base.unit < base.min_mean_cost():
            continue
        s = dual.solve(RoutingProblem(base.Q, base.C, b * base.unit, reference=base.reference, unit=base.unit))
        pts.append({"budget_fraction": float(b), "f_star": s.objective, "price": s.lam, "price_raw": s.lam / base.unit})
    # At price 0 the rule picks each query's best model, ties to the cheaper one. Any budget at or above
    # that plan's cost buys the best possible quality, so the budget stops binding and the price is 0.
    free = dual.plan_cost(base.Cn, dual.assign(base.Q, base.Cn, 0.0))
    curves.append({"kind": kind, "unit_dollars": base.unit, "budget_fraction_where_price_reaches_0": free,
                   "points": pts})

summary = {
    "max_closest_rel_error_where_budget_binds": max(s["closest_rel_error"] for s in smooth if s["price_highs"] > 0),
    "kinks_checked": len(kinks),
    "all_kink_prices_inside_interval": all(k["highs_in_interval"] and k["bisection_in_interval"] for k in kinks),
    "all_kink_solutions_pass_kkt": all(k["both_pass_kkt"] for k in kinks),
    "kinks_with_distinct_highs_and_bisection_prices": sum(abs(k["price_highs"] - k["price_bisection"])
                                                          > 1e-9 * max(1, k["price_highs"]) for k in kinks),
}
print(summary)
run.write("sensitivity", {
    "description": "Step 4.5: central finite differences of f*(b) against the HiGHS shadow price (normalized "
                   "units, steps relative to b), left and right slopes at kinks, and the curve f*(b) with its "
                   "price for the figure. f* comes from the exact dual solve. "
                   "budget_fraction_where_price_reaches_0 is the cost of the best-quality plan with ties to the "
                   "cheaper model, the smallest budget at which the budget no longer binds.",
    "n": N, "summary": summary, "differentiable_points": smooth, "kinks": kinks, "curves": curves,
})
