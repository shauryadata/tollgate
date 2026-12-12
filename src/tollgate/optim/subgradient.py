"""Projected subgradient method on the one-variable dual, written by hand.

Minimize phi(lam) over lam >= 0. At each step take the closed-form assignment for the current
price, read off a subgradient g = b - mean cost, step against it, and project back onto lam >= 0:

    lam_{k+1} = max(0, lam_k - alpha_k g_k)

Step rules:
    diminishing  alpha_k = a / sqrt(k). Converges for any a > 0, but a has units (price per unit
                 of cost squared), so a value tuned in one unit system is wrong in another.
    polyak       alpha_k = (phi(lam_k) - phi*) / g_k^2. Needs the optimal value phi*, here taken
                 from the LP. It is scale-free, because the units cancel.

phi is not differentiable at the optimum, so the iterates need not settle. The method tracks the
best value found, which converges to phi*.

`step_scale` gives a value of a that needs no knowledge of the optimum and no unit choice: the
textbook a = R / G, with R a bound on the optimal price and G a bound on |g|, both read off the data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tollgate.optim.dual import assign


def step_scale(Q: np.ndarray, C: np.ndarray, b: float) -> dict:
    """a = R / G for the diminishing rule, in whatever cost units C and b are given.

    phi(lam) >= lam (b - c_floor) + q_floor (send every query to its cheapest model) and
    phi(lam*) = f* <= q_max (best model on every query), so lam* <= R = (q_max - q_floor) / (b - c_floor).
    The subgradient is b minus the mean cost of some plan, so |g| <= G = max(b - c_floor, c_max - b).
    R has units of price and G of cost, so a = R / G carries the units a step size needs.
    """
    rows = np.arange(Q.shape[0])
    c_floor, q_floor = C.min(1).mean(), Q[rows, C.argmin(1)].mean()
    q_max, c_max = Q.max(1).mean(), C.max(1).mean()
    if b <= c_floor:
        raise ValueError("the budget must exceed the cheapest plan for the price bound to be finite")
    R = (q_max - q_floor) / (b - c_floor)
    G = max(b - c_floor, c_max - b)
    return {"a": float(R / G), "R": float(R), "G": float(G)}


@dataclass
class History:
    lam: np.ndarray
    phi: np.ndarray
    best: np.ndarray
    g: np.ndarray
    step: np.ndarray
    rule: str

    def gap(self, phi_star: float) -> np.ndarray:
        return self.best - phi_star

    def iterations_to(self, phi_star: float, eps: float) -> int | None:
        hit = np.where(self.best - phi_star <= eps)[0]
        return int(hit[0]) + 1 if len(hit) else None


def projected_subgradient(Q: np.ndarray, C: np.ndarray, b: float, iters: int = 400, rule: str = "diminishing",
                          a: float = 1.0, phi_star: float | None = None, lam0: float = 0.0) -> History:
    """C and b may be in any cost unit, the method does not rescale them."""
    if rule == "polyak" and phi_star is None:
        raise ValueError("the Polyak step needs phi_star")
    n = Q.shape[0]
    rows = np.arange(n)
    lam, best = float(lam0), np.inf
    out = {k: np.empty(iters) for k in ("lam", "phi", "best", "g", "step")}
    for k in range(1, iters + 1):
        j = assign(Q, C, lam)
        cost = C[rows, j].mean()
        val = lam * b + (Q[rows, j] - lam * C[rows, j]).mean()
        g = b - cost
        best = min(best, val)
        if rule == "diminishing":
            alpha = a / np.sqrt(k)
        elif rule == "polyak":
            alpha = (val - phi_star) / g**2 if g != 0 else 0.0
        else:
            raise ValueError(f"unknown step rule {rule!r}")
        for key, value in (("lam", lam), ("phi", val), ("best", best), ("g", g), ("step", alpha)):
            out[key][k - 1] = value
        lam = max(0.0, lam - alpha * g)
    return History(**out, rule=rule)
