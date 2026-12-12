"""Step 4 validation checks on seeded synthetic instances. Run without the datasets."""

import numpy as np
import pytest

from tollgate.optim import dual, kkt, lp
from tollgate.optim.problem import RoutingProblem
from tollgate.optim.subgradient import projected_subgradient, step_scale


def instance(seed, n=60, m=5, frac=0.15, binary=False, caps=None):
    rng = np.random.default_rng(seed)
    tiers = np.geomspace(0.02, 1.0, m)
    Q = rng.integers(0, 2, (n, m)).astype(float) if binary else rng.uniform(0, 1, (n, m)) * np.linspace(0.6, 1, m)
    C = tiers * rng.uniform(0.5, 1.5, (n, m))
    return RoutingProblem.from_fraction(Q, C, frac, reference=m - 1, caps=caps)


# ---------- 4.1 solver agreement ----------

@pytest.mark.parametrize("seed", range(3))
def test_cvxpy_total_and_mean_forms_agree_with_highs(seed):
    p = instance(seed, n=120, frac=0.1)
    h = lp.solve_highs(p)
    total, mean = lp.solve_cvxpy(p, form="total"), lp.solve_cvxpy(p, form="mean")
    assert total.objective == pytest.approx(h.objective, abs=1e-7)
    assert mean.objective == pytest.approx(h.objective, abs=1e-6)
    assert total.lam == pytest.approx(h.lam, rel=1e-5)
    assert kkt.check(p, total, tol=1e-6).passed


@pytest.mark.parametrize("seed", range(6))
def test_step_scale_bounds_the_price_and_the_subgradient(seed):
    p = instance(seed, n=150, frac=0.08 + 0.05 * seed)
    sc = step_scale(p.Q, p.Cn, p.b)
    assert lp.solve_highs(p).lam <= sc["R"] + 1e-9
    for lam in np.geomspace(1e-3, 1e3, 50):
        assert abs(dual.subgradient(p.Q, p.Cn, p.b, lam)) <= sc["G"] + 1e-12


def test_step_scale_makes_the_diminishing_rule_unit_free():
    p = instance(4, n=150, frac=0.1)
    runs = []
    for unit in (1.0, 1e-4):
        C, b = p.Cn * unit, p.b * unit
        runs.append(projected_subgradient(p.Q, C, b, iters=300, rule="diminishing", a=step_scale(p.Q, C, b)["a"]))
    np.testing.assert_allclose(runs[0].best, runs[1].best, rtol=1e-9, atol=1e-12)


def test_bisection_trace_records_every_evaluation():
    p = instance(2, frac=0.1)
    trace = []
    lo, hi = dual.bisect_price(p.Q, p.Cn, p.b, trace=trace)
    assert trace[0] == (0.0, False) and trace[-1][1] in (True, False)
    assert all(ok == (dual.plan_cost(p.Cn, dual.assign(p.Q, p.Cn, lam)) <= p.b) for lam, ok in trace)
    assert hi in [lam for lam, ok in trace if ok]
