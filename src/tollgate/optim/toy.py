"""Two queries, two models: the instance used on the slides, solved by hand.

                  cheap model   strong model
    easy query    q = 0.9       q = 1.0
    hard query    q = 0.3       q = 0.9
    cost          1             10            (for both queries)

Budgets are totals over the two queries (T = 11 and T = 15.5). The solver works with means, so it
receives B = T / 2 and returns mean quality, which is total quality / 2. Prices are the same either
way, because objective and budget are both divided by 2.

The four one-model-per-query plans (easy, hard):
    (cheap,  cheap)   cost  2   quality 1.2
    (strong, cheap)   cost 11   quality 1.3
    (cheap,  strong)  cost 11   quality 1.8
    (strong, strong)  cost 20   quality 1.9

Moving a query from cheap to strong costs 9. It gains 0.6 on the hard query and 0.1 on the easy
one, so the hard query has the better rate (0.6 / 9 per unit of cost) and is upgraded first.

Dual function, with the budget relaxed at price lam:
    phi(lam) = T lam + max(0.9 - lam, 1.0 - 10 lam) + max(0.3 - lam, 0.9 - 10 lam)
The easy query prefers strong while lam < 0.1/9 and the hard query prefers strong while lam < 0.6/9.

T = 11. Upgrade the hard query only: plan (cheap, strong), cost 11, total quality 1.8. For every lam
in [0.1/9, 0.6/9] both maxima are attained by that plan and phi(lam) = 11 lam + (0.9 - lam) +
(0.9 - 10 lam) = 1.8, flat. So the dual optimum is the whole interval: T = 11 sits on a kink of the
optimal-quality curve (slope 0.6/9 to the left, 0.1/9 to the right) and the price is not unique.
Any value in [0.1/9, 0.6/9] satisfies the KKT conditions. HiGHS returns 0.6/9.

T = 15.5. After the hard upgrade 4.5 of budget is left, which buys half of the easy upgrade:
x(easy, strong) = 0.5. Total quality 0.9 + 0.5 (0.9) + 0.5 (1.0) = 1.85, with one query split.
The price is the easy query's rate, lam = 0.1/9, where that query is tied between its two models.
Check: phi(1/90) = 15.5/90 + (0.9 - 1/90) + (0.9 - 10/90) = 1.85, equal to the primal value.
"""

from __future__ import annotations

import numpy as np

from tollgate.optim.problem import RoutingProblem

Q = np.array([[0.9, 1.0],
              [0.3, 0.9]])
C = np.array([[1.0, 10.0],
              [1.0, 10.0]])
NAMES = ("cheap", "strong")
QUERIES = ("easy", "hard")
BUDGETS = (11.0, 15.5)
EXPECTED = {11.0: {"total_quality": 1.8, "price_interval": (0.1 / 9, 0.6 / 9), "highs_price": 0.6 / 9},
            15.5: {"total_quality": 1.85, "price": 0.1 / 9, "x_easy_strong": 0.5}}


def problem(total_budget: float) -> RoutingProblem:
    """Mean-budget form of the toy instance. The cheap model's cost (1) is the cost unit."""
    return RoutingProblem(Q, C, budget=total_budget / 2, reference=0, names=NAMES)


def integral_plans() -> list[dict]:
    """All four one-model-per-query plans with total cost and total quality."""
    plans = []
    for e in range(2):
        for h in range(2):
            plans.append({"easy": NAMES[e], "hard": NAMES[h], "total_cost": C[0, e] + C[1, h],
                          "total_quality": Q[0, e] + Q[1, h]})
    return plans


def optimal_total_quality(total_budget: float) -> float:
    """The LP frontier in closed form: upgrade the hard query, then the easy one."""
    t = total_budget
    if t < 2:
        return float("nan")
    if t <= 11:
        return 1.2 + (t - 2) * 0.6 / 9
    if t <= 20:
        return 1.8 + (t - 11) * 0.1 / 9
    return 1.9


def share_plane() -> dict:
    """Total cost and total quality as affine functions of (a, b), each {"constant", "a", "b"}.

    a is the share of the easy query on the strong model and b the share of the hard query on it.
    With a and b fixed, the row constraints are met, so the feasible set is a part of the unit square.
    """
    cheap, strong = NAMES.index("cheap"), NAMES.index("strong")
    easy, hard = QUERIES.index("easy"), QUERIES.index("hard")

    def affine(M: np.ndarray) -> dict:
        return {"constant": float(M[:, cheap].sum()), "a": float(M[easy, strong] - M[easy, cheap]),
                "b": float(M[hard, strong] - M[hard, cheap])}

    return {"total_cost": affine(C), "total_quality": affine(Q)}


def feasible_polygon(total_budget: float) -> list[tuple[float, float]]:
    """Corners of the plans (a, b) in the unit square whose total cost is within the budget, in order."""
    c = share_plane()["total_cost"]

    def slack(point: tuple[float, float]) -> float:
        return total_budget - (c["constant"] + c["a"] * point[0] + c["b"] * point[1])

    square = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    corners = []
    for p, q in zip(square, square[1:] + square[:1], strict=True):
        sp, sq = slack(p), slack(q)
        if sp >= 0:
            corners.append(p)
        if (sp > 0 > sq) or (sp < 0 < sq):  # this edge crosses the budget line
            t = sp / (sp - sq)
            corners.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return corners
