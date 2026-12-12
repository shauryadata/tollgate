"""The two-query, two-model toy instance from the slides (hand solution in tollgate.optim.toy).

Records the four one-model-per-query plans, the LP frontier against the closed form, each solver's
plan and price at total budgets 11 and 15.5, and the feasible set in the plane of the two strong-model
shares (a, b) with each budget's optimum, for figure 11. Budget 11 is a kink, so the solvers may report different
prices, all inside [0.1/9, 0.6/9]. Totals are over the two queries (the solvers work with means).
Writes results/toy.json.
"""

import numpy as np

from tollgate.optim import dual, kkt, lp, toy
from tollgate.results import Run

run = Run(__file__)
frontier = []
for T in np.arange(2.0, 20.5, 0.5):
    s = lp.solve_highs(toy.problem(T))
    frontier.append({"total_budget": float(T), "total_quality_lp": 2 * s.objective,
                     "total_quality_closed_form": toy.optimal_total_quality(T), "price": s.lam})

budgets = {}
for T in toy.BUDGETS:
    p = toy.problem(T)
    per = {}
    for name, solve in (("highs", lp.solve_highs), ("bisection", dual.solve), ("clarabel", lp.solve_cvxpy)):
        s = solve(p)
        per[name] = {"total_quality": 2 * s.objective, "price": s.lam, "x": np.round(s.x, 9),
                     "kkt_passed": kkt.check(p, s).passed}
    lams = np.linspace(0, 0.12, 241)
    budgets[str(T)] = {"solvers": per, "phi_total": [2 * dual.phi(p.Q, p.Cn, p.b, lam) for lam in lams],
                       "phi_price_grid": lams, "expected": toy.EXPECTED[T]}
    print(T, {k: (round(v["total_quality"], 9), round(v["price"], 6)) for k, v in per.items()})

# x rows are (easy, hard) and columns (cheap, strong), so the strong-model shares are column 1.
plane = toy.share_plane() | {"a": "share of the easy query on the strong model",
                              "b": "share of the hard query on the strong model", "budgets": {}}
for key, b in budgets.items():
    corners = toy.feasible_polygon(float(key))
    optimum = [float(b["solvers"]["highs"]["x"][0][1]), float(b["solvers"]["highs"]["x"][1][1])]
    plane["budgets"][key] = {
        "corners": corners, "optimum": optimum, "total_quality": b["solvers"]["highs"]["total_quality"],
        "solvers_agree_on_optimum": all(abs(s["x"][0][1] - optimum[0]) < 1e-6 and abs(s["x"][1][1] - optimum[1]) < 1e-6
                                        for s in b["solvers"].values()),
        "optimum_is_a_corner": any(abs(a - optimum[0]) < 1e-9 and abs(c - optimum[1]) < 1e-9 for a, c in corners)}

summary = {
    "frontier_matches_closed_form": all(abs(f["total_quality_lp"] - f["total_quality_closed_form"]) < 1e-9
                                        for f in frontier),
    "budget_11_total_quality": {k: v["total_quality"] for k, v in budgets["11.0"]["solvers"].items()},
    "budget_11_prices": {k: v["price"] for k, v in budgets["11.0"]["solvers"].items()},
    "budget_11_price_interval": [0.1 / 9, 0.6 / 9],
    "budget_15_5_total_quality": {k: v["total_quality"] for k, v in budgets["15.5"]["solvers"].items()},
    "budget_15_5_prices": {k: v["price"] for k, v in budgets["15.5"]["solvers"].items()},
    "all_kkt_pass": all(v["kkt_passed"] for b in budgets.values() for v in b["solvers"].values()),
}
print(summary)
run.write("toy", {
    "description": "Toy instance: easy query (0.9 cheap, 1.0 strong), hard query (0.3 cheap, 0.9 strong), costs 1 "
                   "and 10. Totals over both queries. Prices are quality per unit of cost (the cheap model's "
                   "cost is the unit). x rows are (easy, hard), columns (cheap, strong).",
    "plans": toy.integral_plans(), "frontier": frontier, "budgets": budgets, "share_plane": plane,
    "summary": summary,
})
