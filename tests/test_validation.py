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


# ---------- 4.2 duality ----------

def test_phi_is_convex_and_never_below_the_optimum():
    p = instance(8, n=200, frac=0.1)
    f = lp.solve_highs(p).objective
    lams = np.linspace(0, 5, 501)
    phis = np.array([dual.phi(p.Q, p.Cn, p.b, lam) for lam in lams])
    assert (phis >= f - 1e-12).all()
    assert (phis[2:] - 2 * phis[1:-1] + phis[:-2] >= -1e-12).all()


# ---------- 4.3 brute force ----------

@pytest.mark.parametrize("binary", [False, True])
def test_lp_bounds_every_integral_plan_and_rounding_stays_within_one_query(binary):
    import itertools

    from tollgate.optim import rounding

    for seed in range(10):
        p = instance(100 + seed, n=6, m=3, frac=0.3, binary=binary)
        plans = np.array(list(itertools.product(range(3), repeat=6)))
        rows = np.arange(6)
        cost, qual = p.C[rows, plans].mean(1), p.Q[rows, plans].mean(1)
        best = qual[cost <= p.budget * (1 + 1e-12)].max()
        h = lp.solve_highs(p, method="highs-ds")
        r = rounding.round_plan(p, h.x)
        assert h.objective >= best - 1e-12 >= r["quality_rounded"] - 2e-12
        assert r["budget_holds"] and (h.objective - r["quality_rounded"]) * p.N <= 1 + 1e-9


def test_pure_rule_can_lose_more_than_one_query_when_queries_tie():
    from tollgate.optim import rounding

    Q, C = np.tile([0.2, 1.0], (6, 1)), np.tile([1.0, 2.0], (6, 1))
    p = RoutingProblem(Q, C, budget=1.5, reference=1)
    h = lp.solve_highs(p, method="highs-ds")
    rule_q = Q[np.arange(6), dual.rule_plan(p)].mean()
    assert h.objective == pytest.approx(0.6)
    assert (h.objective - rule_q) * p.N == pytest.approx(2.4)
    assert (h.objective - rounding.round_plan(p, h.x)["quality_rounded"]) * p.N <= 1 + 1e-9


# ---------- 4.4 random properties ----------

@pytest.mark.parametrize("seed", range(6))
def test_at_most_one_plus_k_split_queries_with_caps(seed):
    rng = np.random.default_rng(seed)
    caps = rng.dirichlet(np.ones(5)) * 1.3
    p = instance(seed, n=150, frac=0.3)
    floor = RoutingProblem(p.Q, p.C, 1.0, caps=caps).min_mean_cost()
    pc = RoutingProblem(p.Q, p.C, 1.2 * floor, caps=caps, reference=p.reference)
    h = lp.solve_highs(pc, method="highs-ds")
    k = int((pc.shares(h.x) >= caps - 1e-9).sum())
    assert len(h.split_queries()) <= 1 + k


# ---------- 4.5 sensitivity ----------

def test_shadow_price_is_the_slope_and_kinks_bracket_it():
    p = instance(9, n=300, frac=0.1)
    h = lp.solve_highs(p)

    def f(b):
        return dual.solve(RoutingProblem(p.Q, p.C, b * p.unit, reference=p.reference, unit=p.unit)).objective

    dh = 1e-9 * p.b
    assert (f(p.b + dh) - f(p.b - dh)) / (2 * dh) == pytest.approx(h.lam, rel=1e-5)
    b_k = dual.plan_cost(p.Cn, dual.assign(p.Q, p.Cn, 1.5 * h.lam))
    left, right = (f(b_k) - f(b_k - dh)) / dh, (f(b_k + dh) - f(b_k)) / dh
    assert left > right
    k = lp.solve_highs(RoutingProblem(p.Q, p.C, b_k * p.unit, reference=p.reference, unit=p.unit))
    assert right - 1e-5 <= k.lam <= left + 1e-5


# ---------- 4.7 numerics ----------

def test_polyak_is_scale_free_and_a_fixed_step_is_not():
    p = instance(3, n=200, frac=0.1)
    f = lp.solve_highs(p).objective
    raw = (p.C, p.budget)
    poly = [projected_subgradient(p.Q, C, b, 100, "polyak", phi_star=f) for C, b in ((p.Cn, p.b), raw)]
    np.testing.assert_allclose(poly[0].best, poly[1].best, rtol=1e-9, atol=1e-12)
    fixed = [projected_subgradient(p.Q, C, b, 100, "diminishing", a=1.0) for C, b in ((p.Cn, p.b), raw)]
    assert abs(fixed[0].best[-1] - fixed[1].best[-1]) > 1e-6


def test_feasibility_tie_epsilon_is_lost_near_quality_one():
    from tollgate import legacy

    Q, C = np.array([[1.0, 1.0]]), np.array([[2e-5, 1e-5]])
    assert legacy.dual_assign(Q, C, 0.0)[0] == 0
    assert dual.assign(Q, C / 1e-5, 0.0)[0] == 1


# ---------- 4.8 infeasibility ----------

def test_budget_exactly_at_the_cheapest_plan_solves():
    p = instance(5, n=400)
    floor = RoutingProblem(p.Q, p.C, p.min_mean_cost(), reference=p.reference)
    s, h = dual.solve(floor), lp.solve_highs(floor)
    assert s.objective == pytest.approx(h.objective, abs=1e-9)
    assert s.mean_cost <= floor.budget * (1 + 1e-12)
