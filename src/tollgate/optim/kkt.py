"""KKT check for a candidate plan and its prices.

For a linear program the KKT conditions are necessary and sufficient, so passing this check
proves the plan optimal, whichever solver produced it. Conditions, scaled to quality units:

    primal feasibility   x >= 0, sum_j x_ij = 1, budget and caps hold
    dual feasibility     lam >= 0, mu >= 0, r_ij >= 0
    complementary slack  lam (b - cost) = 0, mu_j (s_j - share_j) = 0, r_ij x_ij = 0
    stationarity         q_ij - lam c_ij - mu_j - v_i + r_ij = 0

When a solver does not report v and r, they are rebuilt from the prices (v_i = max_j of the
priced quality), so stationarity holds by construction and the test falls on complementary
slackness, which is where an incorrect plan would fail.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from tollgate.optim.problem import RoutingProblem, Solution


@dataclass
class KKTReport:
    primal_simplex: float
    primal_nonneg: float
    primal_budget: float
    primal_caps: float
    dual_lam: float
    dual_mu: float
    dual_reduced: float
    slack_budget: float
    slack_caps: float
    slack_x: float
    stationarity: float
    duality_gap: float
    tol: float
    passed: bool

    def worst(self) -> tuple[str, float]:
        d = {k: v for k, v in asdict(self).items() if k not in ("tol", "passed")}
        k = max(d, key=d.get)
        return k, d[k]

    def as_dict(self) -> dict:
        return asdict(self)


def check(p: RoutingProblem, s: Solution, tol: float = 1e-6, use_solver_duals: bool = True) -> KKTReport:
    x, lam = s.x, s.lam
    mu = s.mu if (p.caps is not None and s.mu is not None) else np.zeros(p.M)
    caps = p.caps if p.caps is not None else np.full(p.M, np.inf)
    priced = p.Q - lam * p.Cn - mu
    if use_solver_duals and s.v is not None:
        v = s.v
        r = s.reduced if s.reduced is not None else v[:, None] - priced
        stationarity = float(np.abs(priced - v[:, None] + r).max())
    else:
        v = priced.max(1)
        r = v[:, None] - priced
        stationarity = 0.0
    cost = float((p.Cn * x).sum() / p.N)
    share = p.shares(x)
    finite = np.isfinite(caps)
    primal_obj = p.objective(x)
    dual_obj = float(v.mean() + lam * p.b + (mu[finite] @ caps[finite] if finite.any() else 0.0))
    rep = dict(
        primal_simplex=float(np.abs(x.sum(1) - 1).max()),
        primal_nonneg=float(max(0.0, -x.min())),
        primal_budget=max(0.0, cost - p.b),
        primal_caps=float(max(0.0, (share - caps)[finite].max())) if finite.any() else 0.0,
        dual_lam=max(0.0, -lam),
        dual_mu=float(max(0.0, -mu.min())),
        dual_reduced=float(max(0.0, -r.min())),
        slack_budget=abs(lam * (p.b - cost)),
        slack_caps=float(np.abs(mu[finite] * (caps[finite] - share[finite])).max()) if finite.any() else 0.0,
        slack_x=float(np.abs(r * x).max()),
        stationarity=stationarity,
        duality_gap=abs(primal_obj - dual_obj),
    )
    return KKTReport(**rep, tol=tol, passed=all(val <= tol for val in rep.values()))
