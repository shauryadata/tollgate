"""Log-barrier interior-point method for the routing LP, written by hand with Newton steps.

For a barrier weight t > 0, the centering problem is

    minimize    F_t(x) = -t f(x) - sum_ij log x_ij - log s(x)
    subject to  sum_j x_ij = 1   for every query i,

with f(x) = (1/N) sum_ij q_ij x_ij the mean quality and s(x) = b - (1/N) sum_ij c_ij x_ij the budget
slack (costs normalized, see problem.py). Its minimizer x*(t) is the point of the central path at t.
Newton's method for equality-constrained problems solves each centering problem, starting from the
previous centre, and t grows by a factor mu between centres.

At x*(t), setting the gradient of the Lagrangian to zero gives dual variables 1 / (t x_ij) for the
bounds x_ij >= 0 and lam(t) = 1 / (t s) for the budget. They are dual feasible, and the duality gap of
the pair is exactly m / t, where m = N M + 1 is the number of inequality constraints. So

    f* - f(x*(t)) <= m / t,   and   f* <= phi(lam(t)) <= f(x*(t)) + m / t,

where phi is the one-variable dual function of dual.py. As t grows, lam(t) tends to the optimal price.
Reference: Boyd and Vandenberghe, Convex Optimization, sections 10.2 and 11.3.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from tollgate.optim.problem import InfeasibleError, RoutingProblem, Solution

ALPHA, BETA = 0.01, 0.5  # backtracking line search
EPS = 1e-7  # default stopping gap bound, a numerical limit (see solve)


@dataclass
class Centre:
    """One point of the central path."""

    t: float
    objective: float
    slack: float
    price: float
    newton_steps: int
    gap_bound: float
    centred: bool  # False if Newton stopped before its decrement test passed, so the price is not reliable


@dataclass
class BarrierResult:
    solution: Solution
    path: list[Centre] = field(default_factory=list)


def _newton_step(x: np.ndarray, u: np.ndarray, grad: np.ndarray) -> np.ndarray:
    """Solve [H A'; A 0] [dx; w] = [-grad; 0] for dx, where H = diag(1/x^2) + u u' and A sums each row.

    x, u and grad are N x M arrays. Without the rank-one term the system splits by query: with weights
    d = x^2, the solution of D dx + A'w = v, A dx = 0 is d (v - v_bar), where v_bar is the d-weighted
    mean of v over the query's models. The rank-one term u u' is then added by the Sherman-Morrison
    formula. Its denominator 1 + u'z is computed as 1 + sum d uc^2, a sum of squares, which stays
    accurate when some x_ij or the budget slack are tiny late in the run.
    """
    d = x * x
    weight = d.sum(1, keepdims=True)
    share = d / weight

    def centred(v):
        # v_ij minus the weighted mean of row i, summed as differences v_ij - v_ik. Subtracting the mean
        # itself would cancel two numbers near t q and lose the small difference that matters late on.
        return ((v[:, :, None] - v[:, None, :]) * share[:, None, :]).sum(2)

    y = -d * centred(grad)
    uc = centred(u)
    z = d * uc
    sigma = float((u * y).sum()) / (1.0 + float((d * uc * uc).sum()))
    dx = y - sigma * z
    # On the query that the plan splits, the budget term dominates the curvature late in the run, and
    # dx is the small difference of two large vectors y and sigma z. The rounding left in that
    # difference breaks A dx = 0, and -t f amplifies any such error by about t q. Project it back.
    return dx - share * dx.sum(1, keepdims=True)


def _change(step: float, gain: float, ratio: np.ndarray, ds: float) -> float:
    """F(x + step dx) - F(x). Written with log1p so that it stays exact when F itself is huge.

    gain = t q'dx, ratio = dx / x, and ds = c'dx / s is the relative change of the budget slack.
    """
    if (step * ratio).min() <= -1 or step * ds >= 1:
        return np.inf
    return -step * gain - float(np.log1p(step * ratio).sum()) - float(np.log1p(-step * ds))


def solve(problem: RoutingProblem, mu: float = 10.0, eps: float = EPS, newton_tol: float = 1e-12,
          max_newton: int = 200) -> BarrierResult:
    """Follow the central path until the gap bound m / t reaches eps. Budget only, no caps.

    The default eps of 1e-7 is a numerical limit. Late in the run the budget's curvature, about
    (c / s)^2 and so about t^2, dominates the Hessian on the query that the plan splits. The Newton
    step there is the small difference of two large vectors (see _newton_step), so its relative
    rounding error grows like t^2 times machine precision. Below a gap bound of about 1e-7 the
    centring stalls on some instances, and the price 1 / (t s) of a point that is not centred is
    wrong. experiments/19_interior_point.py records where this happens.
    """
    if problem.caps is not None:
        raise ValueError("barrier.solve handles the budget only")
    t_start = time.perf_counter()
    problem.check()
    Q, Cn, b, n, k = problem.Q, problem.Cn, problem.b, problem.N, problem.M
    q, c = Q / n, Cn / n
    cheapest = np.zeros_like(Q)
    cheapest[np.arange(n), Cn.argmin(1)] = 1.0
    c_min, c_even = float((c * cheapest).sum()), float(c.sum() / k)
    if b <= c_min * (1 + 1e-12):
        raise InfeasibleError("the budget leaves no strictly feasible plan, so the barrier method cannot start")
    # Strictly feasible start: mostly the cheapest plan, with a little of every model.
    share = 0.5 if c_even <= c_min else min(0.5, 0.5 * (b - c_min) / (c_even - c_min))
    x = (1 - share) * cheapest + share / k

    m = n * k + 1
    t = float(m)
    path, total_steps = [], 0
    while True:
        steps, centred = 0, False
        while steps < max_newton:
            s = b - float((c * x).sum())
            u = c / s
            grad = -t * q - 1.0 / x + u
            dx = _newton_step(x, u, grad)
            decrement = float(((dx / x) ** 2).sum()) + float((u * dx).sum()) ** 2  # dx' H dx
            if decrement / 2 <= newton_tol:
                centred = True
                break
            slope = -decrement  # equals grad'dx when A dx = 0, without the cancellation of the direct sum
            gain, ratio, ds = t * float((q * dx).sum()), dx / x, float((u * dx).sum())
            step = 1.0
            while _change(step, gain, ratio, ds) > ALPHA * step * slope and step > 1e-14:
                step *= BETA
            if step <= 1e-14:
                break
            x = x + step * dx
            steps += 1
        total_steps += steps
        s = b - float((c * x).sum())
        path.append(Centre(t=t, objective=float((q * x).sum()), slack=s, price=1.0 / (t * s),
                           newton_steps=steps, gap_bound=m / t, centred=centred))
        if m / t <= eps * (1 + 1e-9):
            break
        t *= mu
    sol = Solution(x=x, objective=path[-1].objective, mean_cost=problem.mean_cost(x), lam=path[-1].price,
                   solver="log barrier (by hand)", seconds=time.perf_counter() - t_start,
                   info={"newton_steps": total_steps, "centres": len(path), "m": m, "mu": mu,
                         "max_row_residual": float(np.abs(x.sum(1) - 1).max())})
    return BarrierResult(solution=sol, path=path)
