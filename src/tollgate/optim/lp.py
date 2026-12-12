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


def solve_cvxpy(p: RoutingProblem, solver: str = "CLARABEL", form: str = "total", **solver_opts) -> Solution:
    """form="total" states the objective and the budget and cap rows as sums over queries. form="mean"
    divides them by N, as the math is written. Same LP, but an interior-point solver stops on residuals
    of the rows as given, and dividing by N makes its default stopping test about N times looser in
    per-query units (see experiments/09_numerics.py)."""
    import cvxpy as cp

    if form not in ("total", "mean"):
        raise ValueError(f"form must be 'total' or 'mean', got {form!r}")
    p.check()
    n, m = p.N, p.M
    k = 1.0 if form == "total" else 1.0 / n
    x = cp.Variable((n, m), nonneg=True)
    cons = [cp.sum(x, axis=1) == 1, k * cp.sum(cp.multiply(p.Cn, x)) <= k * n * p.b]
    if p.caps is not None:
        cons.append(k * cp.sum(x, axis=0) <= k * n * p.caps)
    prob = cp.Problem(cp.Maximize(k * cp.sum(cp.multiply(p.Q, x))), cons)
    t0 = time.perf_counter()
    prob.solve(solver=solver, **solver_opts)
    seconds = time.perf_counter() - t0
    if prob.status not in ("optimal", "optimal_inaccurate"):
        raise RuntimeError(f"CVXPY with {solver} failed: {prob.status}")
    X = np.asarray(x.value)
    # Budget and cap multipliers are the same in both forms. The per-query multipliers of the rows
    # sum_j x_ij = 1 come out multiplied by k, so divide to get quality units.
    lam = float(cons[1].dual_value)
    mu = np.asarray(cons[2].dual_value, float).ravel() if p.caps is not None else None
    v = np.asarray(cons[0].dual_value, float).ravel() / k
    return Solution(x=X, objective=p.objective(X), mean_cost=p.mean_cost(X), lam=lam,
                    solver=f"CVXPY ({solver}, {form} form)", seconds=seconds, mu=mu, v=v,
                    info={"status": prob.status, "solve_time_reported": prob.solver_stats.solve_time,
                          "setup_seconds_included": True, "form": form})
