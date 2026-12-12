"""The hand-written log-barrier method against HiGHS and against its own theory."""

import numpy as np
import pytest

from tollgate.optim import barrier, dual, lp
from tollgate.optim.problem import InfeasibleError, RoutingProblem


def instance(seed: int, n: int = 12, m: int = 4, fraction: float = 0.4) -> RoutingProblem:
    g = np.random.default_rng(seed)
    Q = g.uniform(0, 1, (n, m))
    C = g.uniform(0.1, 1.0, (n, m)) * np.linspace(0.2, 1.0, m)
    return RoutingProblem.from_fraction(Q, C, fraction, reference=m - 1)


def test_newton_step_matches_dense_kkt_solve():
    g = np.random.default_rng(0)
    n, m = 5, 3
    x = g.dirichlet(np.ones(m), size=n)
    u = g.uniform(0.1, 2.0, (n, m))
    grad = g.normal(size=(n, m))
    H = np.diag(1 / x.ravel() ** 2) + np.outer(u.ravel(), u.ravel())
    A = np.kron(np.eye(n), np.ones((1, m)))
    K = np.block([[H, A.T], [A, np.zeros((n, n))]])
    dense = np.linalg.solve(K, np.r_[-grad.ravel(), np.zeros(n)])[: n * m]
    assert np.allclose(barrier._newton_step(x, u, grad).ravel(), dense, rtol=1e-9, atol=1e-12)


@pytest.mark.parametrize("seed", range(6))
def test_reaches_the_lp_optimum(seed):
    p = instance(seed)
    res = barrier.solve(p)
    h = lp.solve_highs(p)
    assert -1e-12 <= h.objective - res.solution.objective <= res.path[-1].gap_bound
    x = res.solution.x
    assert (x > 0).all() and np.allclose(x.sum(1), 1) and p.mean_cost(x) <= p.budget
    if h.lam > 0:
        assert abs(res.solution.lam - dual.solve(p).lam) <= 1e-5 * h.lam


@pytest.mark.parametrize("seed", range(6))
def test_central_path_obeys_the_gap_bound(seed):
    p = instance(seed)
    res = barrier.solve(p)
    f_star = lp.solve_highs(p).objective
    gaps = [c.gap_bound for c in res.path]
    assert all(a > b for a, b in zip(gaps, gaps[1:], strict=False))
    for c in res.path:
        assert c.centred
        assert f_star - c.objective <= c.gap_bound + 1e-9
        upper = dual.phi(p.Q, p.Cn, p.b, c.price)
        assert f_star - 1e-12 <= upper <= c.objective + c.gap_bound + 1e-9


def test_no_interior_means_no_start():
    p = instance(1)
    floor = RoutingProblem(p.Q, p.C, p.min_mean_cost(), reference=p.reference)
    with pytest.raises(InfeasibleError):
        barrier.solve(floor)
