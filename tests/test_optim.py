"""Optimization core on seeded random instances. Runs without the datasets."""

import numpy as np
import pytest

from tollgate import legacy
from tollgate.optim import caps as capsmod
from tollgate.optim import dual, kkt, lp, rounding, toy
from tollgate.optim.problem import InfeasibleError, RoutingProblem
from tollgate.optim.subgradient import projected_subgradient


def instance(seed, n=60, m=5, frac=0.15, binary=False, caps=None):
    rng = np.random.default_rng(seed)
    tiers = np.geomspace(0.02, 1.0, m)
    Q = rng.integers(0, 2, (n, m)).astype(float) if binary else rng.uniform(0, 1, (n, m)) * np.linspace(0.6, 1, m)
    C = tiers * rng.uniform(0.5, 1.5, (n, m))
    return RoutingProblem.from_fraction(Q, C, frac, reference=m - 1, caps=caps)


# ---------- toy instance ----------

def test_toy_budget_11_is_a_kink():
    p = toy.problem(11.0)
    h, d, c = lp.solve_highs(p), dual.solve(p), lp.solve_cvxpy(p)
    for s in (h, d, c):
        assert 2 * s.objective == pytest.approx(1.8, abs=1e-7)
        assert 0.1 / 9 - 1e-7 <= s.lam <= 0.6 / 9 + 1e-7
        assert kkt.check(p, s).passed
    np.testing.assert_allclose(h.x, [[1, 0], [0, 1]], atol=1e-9)
    assert h.lam == pytest.approx(0.6 / 9, rel=1e-9)
    assert d.lam == pytest.approx(0.1 / 9, rel=1e-9)


def test_toy_budget_15_5_splits_the_easy_query():
    p = toy.problem(15.5)
    for s in (lp.solve_highs(p), dual.solve(p), lp.solve_cvxpy(p)):
        assert 2 * s.objective == pytest.approx(1.85, abs=1e-7)
        assert s.lam == pytest.approx(0.1 / 9, rel=1e-6)
        np.testing.assert_allclose(s.x, [[0.5, 0.5], [0, 1]], atol=1e-6)
    r = rounding.round_plan(p, lp.solve_highs(p).x)
    assert r["split_queries"] == [0] and r["budget_holds"] and 2 * r["quality_rounded"] == pytest.approx(1.8)


def test_toy_plans_and_closed_form_frontier():
    pts = {(pl["easy"], pl["hard"]): (pl["total_cost"], pl["total_quality"]) for pl in toy.integral_plans()}
    assert pts[("cheap", "strong")] == (11.0, pytest.approx(1.8))
    assert pts[("strong", "strong")] == (20.0, pytest.approx(1.9))
    for t in (2.0, 5.0, 11.0, 13.0, 15.5, 20.0):
        assert 2 * lp.solve_highs(toy.problem(t)).objective == pytest.approx(toy.optimal_total_quality(t), abs=1e-9)


# ---------- solver agreement and KKT ----------

@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("frac", [0.05, 0.15, 0.4])
def test_three_solvers_agree_and_pass_kkt(seed, frac):
    p = instance(seed, frac=frac)
    h, d, c = lp.solve_highs(p), dual.solve(p), lp.solve_cvxpy(p)
    assert d.objective == pytest.approx(h.objective, abs=1e-9)
    assert c.objective == pytest.approx(h.objective, abs=1e-6)
    assert d.lam == pytest.approx(h.lam, rel=1e-7, abs=1e-9)
    for s in (h, d, c):
        rep = kkt.check(p, s)
        assert rep.passed, (s.solver, rep.worst())


@pytest.mark.parametrize("seed", range(4))
def test_binary_quality_with_ties(seed):
    p = instance(seed, n=80, binary=True, frac=0.1)
    h, d = lp.solve_highs(p), dual.solve(p)
    assert d.objective == pytest.approx(h.objective, abs=1e-9)
    assert kkt.check(p, d).passed and kkt.check(p, h).passed


def test_kkt_rejects_a_wrong_plan():
    p = instance(3, frac=0.1)
    s = dual.solve(p)
    worse = s.x.copy()
    i = np.where(worse.max(1) == 1)[0][0]
    worse[i] = np.eye(p.M)[np.argmin(p.Cn[i])]
    s.x = worse
    assert not kkt.check(p, s, use_solver_duals=False).passed


def test_matches_legacy_raw_dollar_lp():
    p = instance(7, n=50, frac=0.08)
    res, _ = legacy.solve_lp(p.Q, p.C, p.budget)
    h = lp.solve_highs(p)
    assert h.objective == pytest.approx(-res.fun, abs=1e-10)
    assert h.lam_raw(p) == pytest.approx(-res.ineqlin.marginals[0], rel=1e-8)


# ---------- structure of the solution ----------

@pytest.mark.parametrize("seed", range(8))
def test_at_most_one_split_query_without_caps(seed):
    p = instance(seed, n=100, frac=0.12)
    assert len(lp.solve_highs(p, method="highs-ds").split_queries()) <= 1
    assert len(dual.solve(p).split_queries()) <= 1


@pytest.mark.parametrize("seed", range(5))
def test_rounding_loses_at_most_one_query(seed):
    p = instance(seed, n=100, frac=0.12)
    r = rounding.round_plan(p, lp.solve_highs(p, method="highs-ds").x)
    assert r["budget_holds"] and 0 <= r["quality_lost"] <= 1 / p.N + 1e-12


def test_rule_cost_never_rises_with_price():
    p = instance(11, n=200, binary=True)
    lams = np.concatenate([[0], np.geomspace(1e-4, 1e3, 400)])
    costs = [dual.plan_cost(p.Cn, dual.assign(p.Q, p.Cn, lam)) for lam in lams]
    assert (np.diff(costs) <= 1e-15).all()


def test_weak_and_strong_duality():
    p = instance(5, frac=0.1)
    h = lp.solve_highs(p)
    for lam in np.geomspace(1e-3, 1e2, 200):
        assert dual.phi(p.Q, p.Cn, p.b, lam) >= h.objective - 1e-12
    assert dual.phi(p.Q, p.Cn, p.b, h.lam) == pytest.approx(h.objective, abs=1e-10)


def test_subgradient_methods_reach_the_optimum():
    p = instance(2, n=200, frac=0.1)
    f = lp.solve_highs(p).objective
    poly = projected_subgradient(p.Q, p.Cn, p.b, iters=400, rule="polyak", phi_star=f)
    dim = projected_subgradient(p.Q, p.Cn, p.b, iters=2000, rule="diminishing", a=5.0)
    assert poly.best[-1] - f < 1e-8
    assert dim.best[-1] - f < 1e-4
    assert (np.diff(dim.best) <= 0).all() and (dim.best >= f - 1e-12).all()


# ---------- caps ----------

def test_caps_prices_and_rule():
    caps = np.array([0.3, 0.3, 0.3, 0.3, 0.05])
    p = instance(4, n=120, frac=0.3, caps=caps)
    h = lp.solve_highs(p, method="highs-ds")
    assert kkt.check(p, h).passed
    assert (h.mu >= -1e-12).all() and (p.shares(h.x) <= caps + 1e-9).all()
    binding = int((h.mu > 1e-9).sum()) + int(h.lam > 1e-9)
    assert len(h.split_queries()) <= max(1, binding)
    rule = capsmod.priced_rule(p.Q, p.Cn, h.lam, h.mu)
    whole = np.where(h.x.max(1) > 1 - 1e-9)[0]
    agree = (rule[whole] == h.x[whole].argmax(1)).mean()
    assert agree > 0.95


def test_greedy_respects_caps_and_budget():
    caps = np.array([0.3, 0.3, 0.3, 0.3, 0.1])
    p = instance(6, n=150, frac=0.2, caps=caps)
    order = np.random.default_rng(0).permutation(p.N)
    a, lam = capsmod.greedy_tuned(p.Q, p.Cn, p.b, caps, order)
    assert (np.bincount(a, minlength=p.M) / p.N <= caps + 1e-12).all()
    assert dual.plan_cost(p.Cn, a) <= p.b + 1e-12
    assert lp.solve_highs(p).objective >= p.objective(np.eye(p.M)[a]) - 1e-12


# ---------- infeasibility ----------

def test_budget_below_cheapest_plan_is_caught():
    p = instance(0)
    low = RoutingProblem(p.Q, p.C, 0.99 * p.min_mean_cost(), reference=p.reference)
    with pytest.raises(InfeasibleError, match="below the cheapest possible plan"):
        lp.solve_highs(low)
    with pytest.raises(InfeasibleError):
        dual.solve(low)


def test_caps_that_cannot_absorb_traffic_are_caught():
    p = instance(0, caps=np.full(5, 0.15))
    with pytest.raises(InfeasibleError, match="add up to 0.75"):
        p.check()


def test_budget_below_capped_minimum_is_caught():
    caps = np.array([0.1, 0.1, 0.3, 0.5, 0.5])
    p = instance(1, caps=caps)
    uncapped_floor = p.C.min(1).mean()
    assert p.min_mean_cost() > uncapped_floor
    q = RoutingProblem(p.Q, p.C, 0.5 * (uncapped_floor + p.min_mean_cost()), caps=caps, reference=p.reference)
    with pytest.raises(InfeasibleError, match="respects the caps"):
        q.check()
