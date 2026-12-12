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
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tollgate.optim.dual import assign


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
