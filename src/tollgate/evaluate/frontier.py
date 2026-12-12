"""Cost-quality frontiers of a router, scored on held-out data.

A predictor gives a predicted quality and cost for every held-out query and model. For a price lam the
dual rule sends each query to argmax_j (qhat_ij - lam chat_ij), ties toward the cheaper model. Scoring
that plan with the true quality and cost gives one (mean cost, mean quality) point, and sweeping lam
traces the router's policies. The upper concave envelope of the points is what the router delivers
when it may mix two neighbouring policies at random.

Baselines: each single model, the best mix of single models (envelope of the single-model points),
and the oracle (the same sweep on the true values, which traces the LP's optimal frontier).
The envelope and interpolation helpers are the verified feasibility ones (tollgate.legacy).
"""

from __future__ import annotations

import numpy as np

from tollgate.legacy import cost_for_q, q_at_cost, upper_envelope
from tollgate.optim import dual

# Normalized prices: 0, then 1e-4 to 1e5 per unit of the reference model's mean predicted cost.
PRICES = np.concatenate([[0.0], np.geomspace(1e-4, 1e5, 451)])
FRACTIONS = (0.05, 0.10, 0.25, 0.50, 1.00)

__all__ = ["PRICES", "FRACTIONS", "assignments", "per_query", "points", "summary", "upper_envelope",
           "q_at_cost", "cost_for_q"]


def assignments(Qh: np.ndarray, Ch: np.ndarray, ref: int, prices=PRICES) -> np.ndarray:
    """One row per price: the model chosen for each query."""
    Cn = Ch / Ch[:, ref].mean()
    return np.array([dual.assign(Qh, Cn, lam) for lam in prices], dtype=np.int16)


def per_query(A: np.ndarray, Q: np.ndarray, C: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """True cost and quality of every query under every policy, shape (policies, queries)."""
    rows = np.arange(Q.shape[0])
    return C[rows, A], Q[rows, A]


def points(A: np.ndarray, Q: np.ndarray, C: np.ndarray) -> np.ndarray:
    cost, qual = per_query(A, Q, C)
    return np.c_[cost.mean(1), qual.mean(1)]


def summary(hull: np.ndarray, single: np.ndarray, ref: int, fractions=FRACTIONS, below_ref=(0.005,)) -> dict:
    """Headline numbers of one frontier against the reference model.

    single: (models, 2) array of (mean cost, mean quality). Savings are relative to the reference's cost
    at the reference's quality (or a little below it, `below_ref` quality points as fractions).
    """
    c_ref, q_ref = single[ref]
    zero = upper_envelope(single)
    match = cost_for_q(hull, q_ref)
    out = {"max_quality": float(hull[-1, 1]), "cost_at_max_quality": float(hull[-1, 0]),
           "reference_cost": float(c_ref), "reference_quality": float(q_ref),
           "cost_to_match_reference": match if np.isfinite(match) else None,
           "saving_at_reference_quality_pct": 100 * (1 - match / c_ref) if np.isfinite(match) else None}
    for d in below_ref:
        m = cost_for_q(hull, q_ref - d)
        out[f"saving_at_{d * 100:g}_points_below_pct"] = 100 * (1 - m / c_ref) if np.isfinite(m) else None
    for f in fractions:
        q_r, q_z = q_at_cost(hull, f * c_ref), q_at_cost(zero, f * c_ref)
        key = f"{f * 100:g}pct"
        out[f"quality_at_{key}"] = None if np.isnan(q_r) else q_r
        out[f"single_mix_quality_at_{key}"] = None if np.isnan(q_z) else q_z
        out[f"gain_over_single_mix_at_{key}"] = None if np.isnan(q_r) or np.isnan(q_z) else q_r - q_z
    return out
