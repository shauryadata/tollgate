"""Turn an LP plan into one model per query.

A basic optimal plan splits at most one query when only the budget binds (at most 1 + K with K
binding caps). Sending each split query to its cheaper option never raises the cost, so the plan
stays within budget, and since quality is in [0, 1] each rounding loses at most 1/N of mean quality.
"""

from __future__ import annotations

import numpy as np

from tollgate.optim.problem import RoutingProblem


def round_plan(p: RoutingProblem, x: np.ndarray, tol: float = 1e-9) -> dict:
    support = x > tol
    split = np.where(support.sum(1) > 1)[0]
    a = x.argmax(1)
    for i in split:
        options = np.where(support[i])[0]
        a[i] = options[np.argmin(p.Cn[i, options])]
    X = np.zeros_like(x)
    X[np.arange(p.N), a] = 1.0
    q_lp, q_round = p.objective(x), p.objective(X)
    cost_round = p.mean_cost(X)
    caps_excess = 0.0 if p.caps is None else float(max(0.0, (p.shares(X) - p.caps).max()))
    return {
        "assignment": a, "split_queries": split.tolist(), "quality_lp": q_lp, "quality_rounded": q_round,
        "quality_lost": q_lp - q_round, "quality_lost_in_queries": (q_lp - q_round) * p.N,
        "mean_cost_lp": p.mean_cost(x), "mean_cost_rounded": cost_round, "budget": p.budget,
        "budget_holds": bool(cost_round <= p.budget * (1 + 1e-12)), "cap_excess": caps_excess,
    }
