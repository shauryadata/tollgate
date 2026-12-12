"""Verbatim port of the feasibility helpers (routing_lib.py, verify.py, feas_rb_lp.py, feas_rb_cap.py).

Kept unchanged so the feasibility numbers can be reproduced before anything is refactored.
Costs are raw dollars here. The refactored core in `tollgate.optim` works in normalized units
and is checked against these functions in the tests.
"""

from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.optimize import linprog


def dual_assign(Qh, Ch, lam):
    """Closed-form inner solution of the Lagrangian: each query goes to argmax_j (q_ij - lam * c_ij)."""
    return np.argmax(Qh - lam * Ch - 1e-12 * Ch, axis=1)


def realized(assign, Q, C):
    idx = np.arange(len(assign))
    return C[idx, assign].mean(), Q[idx, assign].mean()


def sweep(Qh, Ch, Q, C, lams):
    pts = []
    for lam in lams:
        a = dual_assign(Qh, Ch, lam)
        pts.append(realized(a, Q, C))
    return np.array(pts)  # columns: mean cost, mean quality


def upper_envelope(pts):
    """Non-decreasing upper concave envelope of (cost, quality) points (mixing two policies is allowed)."""
    p = np.unique(np.round(np.asarray(pts, float), 12), axis=0)
    p = p[np.lexsort((-p[:, 1], p[:, 0]))]
    hull = []
    for c, q in p:
        if hull and q <= hull[-1][1]:
            continue
        while len(hull) >= 2:
            (c1, q1), (c2, q2) = hull[-2], hull[-1]
            if (q2 - q1) * (c - c1) <= (q - q1) * (c2 - c1):
                hull.pop()
            else:
                break
        hull.append((c, q))
    return np.array(hull)


def q_at_cost(hull, c):
    if c < hull[0, 0]:
        return np.nan
    return float(np.interp(c, hull[:, 0], hull[:, 1]))


def cost_for_q(hull, q):
    if q > hull[-1, 1] + 1e-12:
        return np.inf
    if q <= hull[0, 1]:
        return float(hull[0, 0])
    return float(np.interp(q, hull[:, 1], hull[:, 0]))


def lam_for_budget(Qh, Ch, B, lo=0.0, hi=1e9, iters=80):
    """Smallest lam whose dual policy has mean (predicted) cost <= B. Cost is non-increasing in lam."""
    a = dual_assign(Qh, Ch, lo)
    if Ch[np.arange(len(a)), a].mean() <= B:
        return lo
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        a = dual_assign(Qh, Ch, mid)
        if Ch[np.arange(len(a)), a].mean() <= B:
            hi = mid
        else:
            lo = mid
    return hi


def min_cost_mix(pts, q_target):
    """Cheapest randomized mix of policies (rows: cost, quality) reaching q_target."""
    c, q = pts[:, 0], pts[:, 1]
    r = linprog(c, A_ub=[-q], b_ub=[-q_target], A_eq=[np.ones(len(c))], b_eq=[1], bounds=(0, 1), method="highs")
    return r.fun if r.status == 0 else np.inf


def max_q_mix(pts, budget):
    c, q = pts[:, 0], pts[:, 1]
    r = linprog(-q, A_ub=[c], b_ub=[budget], A_eq=[np.ones(len(c))], b_eq=[1], bounds=(0, 1), method="highs")
    return -r.fun if r.status == 0 else np.nan


def solve_lp(Qm, Cm, B, caps=None):
    """max sum q_ij x_ij / n  s.t. sum_j x_ij = 1, mean cost <= B, optional per-model share caps, x >= 0."""
    n, M = Qm.shape
    Aeq = sparse.kron(sparse.eye(n), np.ones((1, M)), format="csr")
    rows = [sparse.csr_matrix(Cm.reshape(1, -1) / n)]
    b = [B]
    if caps is not None:
        for j, cap in enumerate(caps):
            v = np.zeros((n, M))
            v[:, j] = 1.0 / n
            rows.append(sparse.csr_matrix(v.reshape(1, -1)))
            b.append(cap)
    res = linprog(-Qm.reshape(-1) / n, A_ub=sparse.vstack(rows).tocsr(), b_ub=np.array(b), A_eq=Aeq,
                  b_eq=np.ones(n), bounds=(0, None), method="highs")
    assert res.status == 0, res.message
    return res, res.x.reshape(n, M)


def greedy(Qm, Cm, lam, caps, order):
    """First come, first served: each query takes its best-scoring model that still has capacity."""
    n = Qm.shape[0]
    left = np.floor(caps * n + 1e-9).astype(int)
    a = np.empty(n, int)
    score = Qm - lam * Cm - 1e-9 * Cm
    for i in order:
        for j in np.argsort(-score[i]):
            if left[j] > 0:
                left[j] -= 1
                a[i] = j
                break
    return a


def greedy_tuned(Qm, Cm, B, caps, order):
    """Smallest price whose greedy plan has predicted mean cost <= B (bisection on a log scale)."""
    n = Qm.shape[0]
    pc = lambda a: Cm[np.arange(n), a].mean()  # noqa: E731
    a0 = greedy(Qm, Cm, 0.0, caps, order)
    if pc(a0) <= B:
        return a0, 0.0
    lo, hi = 1e-3, 1e8
    for _ in range(50):
        mid = np.sqrt(lo * hi)
        a = greedy(Qm, Cm, mid, caps, order)
        if pc(a) <= B:
            hi = mid
        else:
            lo = mid
    return greedy(Qm, Cm, hi, caps, order), hi
