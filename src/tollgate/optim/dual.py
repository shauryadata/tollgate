"""The Lagrangian dual of the budget constraint, solved in closed form for a fixed price.

Relax the budget with a price lam >= 0:

    L(x, lam) = (1/N) sum_ij (q_ij - lam * c_ij) x_ij + lam * b

For a fixed lam the maximization over x splits by query: each query goes to
argmax_j (q_ij - lam * c_ij). That gives the dual function

    phi(lam) = lam * b + (1/N) sum_i max_j (q_ij - lam * c_ij),

which is convex and piecewise linear, and b - (1/N) sum_i c_{i, j_i(lam)} is a subgradient.
The mean cost of the rule never increases as lam rises, so bisection finds the smallest price
that meets the budget. Ties go to the cheaper model, which makes the cost monotone.
"""

from __future__ import annotations

import time

import numpy as np

from tollgate.optim.problem import InfeasibleError, RoutingProblem, Solution

TIE_TOL = 1e-12
# A mean over thousands of costs carries rounding error near 1e-13 of its size, so a plan whose cost
# equals the budget can come out a hair above it. Accept that much (see experiments/10_infeasibility.py).
BUDGET_RTOL = 1e-12


def assign(Q: np.ndarray, Cn: np.ndarray, lam: float, mu: np.ndarray | None = None) -> np.ndarray:
    """argmax_j (q_ij - lam * c_ij - mu_j) for every query, ties broken toward the cheaper model."""
    S = Q - lam * Cn
    if mu is not None:
        S = S - mu
    top = S.max(1, keepdims=True)
    near = S >= top - TIE_TOL * (1.0 + np.abs(top))
    return np.where(near, Cn, np.inf).argmin(1)


def plan_cost(Cn: np.ndarray, a: np.ndarray) -> float:
    return float(Cn[np.arange(len(a)), a].mean())


def phi(Q: np.ndarray, Cn: np.ndarray, b: float, lam: float, mu=None, caps=None) -> float:
    """Dual function. With caps, mu are the cap prices and caps the shares."""
    S = Q - lam * Cn if mu is None else Q - lam * Cn - mu
    val = lam * b + float(S.max(1).mean())
    if mu is not None:
        val += float(np.dot(mu, caps))
    return val


def subgradient(Q: np.ndarray, Cn: np.ndarray, b: float, lam: float) -> float:
    return b - plan_cost(Cn, assign(Q, Cn, lam))


def bisect_price(Q: np.ndarray, Cn: np.ndarray, b: float, rel_tol: float = 1e-14,
                 max_iter: int = 300, trace: list | None = None) -> tuple[float, float]:
    """Bracket [lo, hi] around the smallest price whose rule meets the budget.

    The rule at hi meets the budget, the rule at lo does not (lo == hi == 0 if the budget never binds).
    If `trace` is a list, each rule evaluation appends (price tried, whether its plan meets the budget).
    """
    def meets(lam: float) -> bool:
        ok = plan_cost(Cn, assign(Q, Cn, lam)) <= b * (1 + BUDGET_RTOL)
        if trace is not None:
            trace.append((float(lam), bool(ok)))
        return ok

    if meets(0.0):
        return 0.0, 0.0
    hi = 1.0
    while not meets(hi):
        hi *= 2.0
        if hi > 1e15:
            raise InfeasibleError("no price meets the budget: it is below the cheapest possible plan")
    lo = 0.0
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        if mid <= lo or mid >= hi or hi - lo <= rel_tol * hi:
            break
        if meets(mid):
            hi = mid
        else:
            lo = mid
    return lo, hi


def solve(problem: RoutingProblem) -> Solution:
    """Exact LP optimum without an LP solver (budget only, no caps).

    At the bisection price some queries are tied between a cheaper and a dearer model, and each of
    them trades quality for cost at the same rate, the price itself. Upgrade them one at a time until
    the budget is spent. At most one query ends up split, and the plan's value equals phi at the price,
    which certifies optimality by weak duality.
    """
    if problem.caps is not None:
        raise ValueError("dual.solve handles the budget only, use lp.solve_highs for caps")
    t0 = time.perf_counter()
    problem.check()
    Q, Cn, b, n = problem.Q, problem.Cn, problem.b, problem.N
    lo, hi = bisect_price(Q, Cn, b)
    a_hi = assign(Q, Cn, hi)
    x = np.zeros_like(Q)
    x[np.arange(n), a_hi] = 1.0
    lam, split = hi, -1
    if hi > 0:
        a_lo = assign(Q, Cn, lo)
        moved = np.where(a_lo != a_hi)[0]
        dc = Cn[moved, a_lo[moved]] - Cn[moved, a_hi[moved]]
        dq = Q[moved, a_lo[moved]] - Q[moved, a_hi[moved]]
        order = np.lexsort((moved, -(dq / dc)))
        room = b * n - Cn[np.arange(n), a_hi].sum()
        for k in order:
            i = moved[k]
            if room <= 0:
                break
            t = min(1.0, room / dc[k])
            x[i, a_hi[i]] -= t
            x[i, a_lo[i]] += t
            room -= t * dc[k]
            if t < 1.0:
                split, lam = int(i), float(dq[k] / dc[k])
                break
    seconds = time.perf_counter() - t0
    return Solution(x=x, objective=problem.objective(x), mean_cost=problem.mean_cost(x), lam=lam,
                    solver="dual bisection", seconds=seconds,
                    info={"bracket": (lo, hi), "split_query": split, "phi_at_lam": phi(Q, Cn, b, lam)})


def rule_plan(problem: RoutingProblem) -> np.ndarray:
    """The pure dual rule: one model per query at the smallest price that meets the budget."""
    _, hi = bisect_price(problem.Q, problem.Cn, problem.b)
    return assign(problem.Q, problem.Cn, hi)
