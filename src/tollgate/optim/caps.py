"""Per-model traffic caps: the LP against a first-come-first-served greedy policy.

With caps the LP prices each model's capacity (mu_j) as well as the budget, and the closed-form
rule becomes argmax_j (q_ij - lam c_ij - mu_j). A greedy policy without capacity prices serves
queries in arrival order, each taking its best-scoring model that still has room. To compare fairly,
the greedy price is tuned so the greedy plan spends the same budget (ported from feas_rb_cap.py).
"""

from __future__ import annotations

import numpy as np


def greedy_fcfs(Qh: np.ndarray, Cn: np.ndarray, lam: float, caps: np.ndarray, order: np.ndarray) -> np.ndarray:
    n = Qh.shape[0]
    left = np.floor(caps * n + 1e-9).astype(int)
    a = np.full(n, -1)
    score = Qh - lam * Cn - 1e-9 * Cn
    for i in order:
        for j in np.argsort(-score[i]):
            if left[j] > 0:
                left[j] -= 1
                a[i] = j
                break
    if (a < 0).any():
        raise ValueError("the caps cannot hold every query")
    return a


def greedy_tuned(Qh: np.ndarray, Cn: np.ndarray, b: float, caps: np.ndarray, order: np.ndarray,
                 lo: float = 1e-6, hi: float = 1e6, iters: int = 60) -> tuple[np.ndarray, float]:
    """Smallest price (bisection on a log scale) whose greedy plan has predicted mean cost <= b."""
    n = Qh.shape[0]
    cost = lambda a: Cn[np.arange(n), a].mean()  # noqa: E731
    a0 = greedy_fcfs(Qh, Cn, 0.0, caps, order)
    if cost(a0) <= b:
        return a0, 0.0
    for _ in range(iters):
        mid = np.sqrt(lo * hi)
        if cost(greedy_fcfs(Qh, Cn, mid, caps, order)) <= b:
            hi = mid
        else:
            lo = mid
    return greedy_fcfs(Qh, Cn, hi, caps, order), hi


def priced_rule(Qh: np.ndarray, Cn: np.ndarray, lam: float, mu: np.ndarray) -> np.ndarray:
    """The capped closed-form rule for given budget and cap prices."""
    from tollgate.optim.dual import assign

    return assign(Qh, Cn, lam, mu)
