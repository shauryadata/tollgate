"""Two independent LP solvers for the routing problem.

HiGHS (through scipy.optimize.linprog) is a simplex or interior-point code that returns a vertex
of the polytope and all dual values. CVXPY with Clarabel is an interior-point conic solver reached
through a modeling layer, used as an independent toolbox check. Both work in normalized cost units.

Dual values, in the units used everywhere in this package:
    lam     price of the budget, quality per normalized cost unit (>= 0)
    mu_j    price of model j's cap, quality per unit of traffic share (>= 0)
    v_i     value of query i at the optimum, v_i = max_j (q_ij - lam c_ij - mu_j)
    r_ij    reduced cost, v_i - (q_ij - lam c_ij - mu_j) >= 0, zero wherever x_ij > 0
"""

from __future__ import annotations

import time

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

from tollgate.optim.problem import RoutingProblem, Solution


def constraint_matrices(p: RoutingProblem):
    n, m = p.N, p.M
    A_eq = sparse.kron(sparse.eye(n), np.ones((1, m)), format="csr")
    rows = [sparse.csr_matrix(p.Cn.reshape(1, -1) / n)]
    b_ub = [p.b]
    if p.caps is not None:
        rows.append(sparse.kron(np.ones((1, n)), sparse.eye(m), format="csr") / n)
        b_ub.extend(p.caps)
    return A_eq, sparse.vstack(rows).tocsr(), np.array(b_ub, float)


def solve_highs(p: RoutingProblem, method: str = "highs") -> Solution:
    p.check()
    n, m = p.N, p.M
    A_eq, A_ub, b_ub = constraint_matrices(p)
    t0 = time.perf_counter()
    res = linprog(-p.Q.ravel() / n, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=np.ones(n), bounds=(0, None),
                  method=method)
    seconds = time.perf_counter() - t0
    if res.status != 0:
        raise RuntimeError(f"HiGHS failed: {res.message}")
    x = res.x.reshape(n, m)
    duals = -res.ineqlin.marginals
    return Solution(
        x=x, objective=-res.fun, mean_cost=p.mean_cost(x), lam=float(duals[0]), solver=f"HiGHS ({method})",
        seconds=seconds, mu=duals[1:].copy() if p.caps is not None else None,
        v=-n * res.eqlin.marginals, reduced=n * res.lower.marginals.reshape(n, m),
        info={"iterations": int(res.nit), "message": res.message})


def solve_cvxpy(p: RoutingProblem, solver: str = "CLARABEL", **solver_opts) -> Solution:
    import cvxpy as cp

    p.check()
    n, m = p.N, p.M
    x = cp.Variable((n, m), nonneg=True)
    cons = [cp.sum(x, axis=1) == 1, cp.sum(cp.multiply(p.Cn, x)) / n <= p.b]
    if p.caps is not None:
        cons.append(cp.sum(x, axis=0) / n <= p.caps)
    prob = cp.Problem(cp.Maximize(cp.sum(cp.multiply(p.Q, x)) / n), cons)
    t0 = time.perf_counter()
    prob.solve(solver=solver, **solver_opts)
    seconds = time.perf_counter() - t0
    if prob.status not in ("optimal", "optimal_inaccurate"):
        raise RuntimeError(f"CVXPY with {solver} failed: {prob.status}")
    X = np.asarray(x.value)
    # CVXPY reports the multiplier of each constraint row as written. Our rows are divided by n,
    # so rescale the per-query multipliers to quality units.
    lam = float(cons[1].dual_value)
    mu = np.asarray(cons[2].dual_value, float).ravel() if p.caps is not None else None
    v = n * np.asarray(cons[0].dual_value, float).ravel()
    return Solution(x=X, objective=float(prob.value), mean_cost=p.mean_cost(X), lam=lam,
                    solver=f"CVXPY ({solver})", seconds=seconds, mu=mu, v=v,
                    info={"status": prob.status, "solve_time_reported": prob.solver_stats.solve_time,
                          "setup_seconds_included": True})
