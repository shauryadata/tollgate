"""The routing analysis on made-up answers whose right results can be worked out by hand."""

from dataclasses import replace

import numpy as np
import pytest

from tollgate.live import analysis as A
from tollgate.live import routing as R
from tollgate.live.routing import FRACTIONS, Pipeline, Question, Table
from tollgate.optim import dual, lp
from tollgate.optim.problem import RoutingProblem

HALF, FULL = FRACTIONS.index(0.50), FRACTIONS.index(1.00)


def two_kinds(n=200, share_hard=0.5):
    """A cheap option that is right on easy tasks only, and one at four times the price that is always right."""
    hard = np.arange(n) % 100 < 100 * share_hard
    Q = np.c_[~hard, np.ones(n)].astype(float)
    return Table(("cheap", "dear"), 1, Q, np.tile([1.0, 4.0], (n, 1)), np.full(n, "mmlu_pro"),
                 np.where(hard, "mmlu_pro:hard", "mmlu_pro:easy"))


def noisy(n_mmlu=120, n_code=60, options=4, seed=0, categories=5):
    rng = np.random.default_rng(seed)
    family = np.array(["mmlu_pro"] * n_mmlu + ["livecodebench"] * n_code)
    kind = rng.integers(categories, size=len(family))
    strength = rng.uniform(0.3, 0.95, (2, categories, options))
    Q = (rng.random((len(family), options)) < strength[(family == "livecodebench").astype(int), kind]).astype(float)
    C = np.geomspace(1, 30, options) * rng.lognormal(0, 0.4, (len(family), options)) / 1000
    return Table(tuple("abcdefgh"[:options]), options - 1, Q, C, family, np.char.add(family, np.char.mod(":%d", kind)))


MENU = {"all": (("a", "b", "c", "d"), "d"), "two": (("a", "d"), "d")}
ASKED = tuple(Question(m, r, w) for m in MENU for r in R.ROUTERS for w in R.WORKLOADS)


# The router


def test_the_router_beats_the_mix_by_the_known_amount():
    """The cheap option costs 1 of the 4 units and misses the hard tasks, a share b of them.

    With twice the cheapest budget, the mix moves a third of all tasks to the dear option and fixes b / 3. The router
    moves only hard ones: it fixes a third of all tasks, or all b of them if they are fewer.
    """
    for share_hard in (0.5, 0.2):
        t = two_kinds(share_hard=share_hard)
        for mask in R.split_masks(t.family, range(5)):
            found = R.score_policy("category", t.rows(mask), t.rows(~mask), "mmlu_pro")
            b = (t.category[~mask] == "mmlu_pro:hard").mean()
            assert found["mix"][HALF] == pytest.approx(1 - b + b / 3)
            assert found["gain"][HALF] == pytest.approx(min(b, 1 / 3) - b / 3)
            assert found["gain"][FULL] == pytest.approx(0) and found["gain"][FRACTIONS.index(0.25)] == pytest.approx(0)
            assert found["router"][0] is None and found["mix"][1] is None  # 5% and 10% buy no plan at all


def test_a_router_that_sees_only_the_family_has_nothing_to_go_on():
    t = two_kinds()
    mask = R.split_masks(t.family, [3])[0]
    found = R.score_policy("family", t.rows(mask), t.rows(~mask), "mmlu_pro")
    assert found["gain"][HALF] == pytest.approx(0) and found["gain"][FULL] == pytest.approx(0)


# Weights


def test_a_weighted_table_is_the_same_as_repeating_its_tasks(monkeypatch):
    monkeypatch.setattr(R, "FAMILY_SIZE", {"mmlu_pro": 3, "livecodebench": 1})
    t = noisy(40, 40)
    assert set(R.weights(t.family, "pooled")) == {1.5, 0.5}
    again = np.repeat(np.arange(80), np.where(t.family == "mmlu_pro", 3, 1))
    fit = noisy(40, 40, seed=0).rows(np.arange(80) % 2 == 0)
    for router in ("category", "oracle"):
        weighted = R.score_policy(router, fit, t, "pooled")
        monkeypatch.setattr(R, "weights", lambda family, workload: np.ones(len(family)))
        repeated = R.score_policy(router, fit, t.rows(again), "pooled")
        monkeypatch.undo()
        monkeypatch.setattr(R, "FAMILY_SIZE", {"mmlu_pro": 3, "livecodebench": 1})
        for k in weighted:
            assert np.array(weighted[k], float) == pytest.approx(np.array(repeated[k], float), nan_ok=True)


def test_a_weighted_problem_has_the_same_optimum_in_highs():
    t = noisy(60, 30)
    w = R.weights(t.family, "pooled")
    assert w.mean() == pytest.approx(1) and w[0] * 60 / (w[-1] * 30) == pytest.approx(11904 / 967)
    for fraction in (0.1, 0.25, 0.5):
        p = RoutingProblem(t.Q * w[:, None], t.C * w[:, None], fraction * np.average(t.C[:, 3], weights=w), reference=3)
        ours, highs = dual.solve(p), lp.solve_highs(p)
        assert ours.objective == pytest.approx(highs.objective, abs=1e-9)
        # The same plan, valued with the weights written out.
        assert ours.objective == pytest.approx(np.average((t.Q * ours.x).sum(1), weights=w), abs=1e-12)
        assert np.average((t.C * ours.x).sum(1), weights=w) <= p.budget * (1 + 1e-9)


def test_plans_use_the_whole_budget_and_the_oracle_is_the_best_of_them():
    t = noisy(90, 45)
    for workload in R.WORKLOADS:
        s = t.rows(R.of_workload(t.family, workload))
        oracle, router = (A.plan(name, s, s, workload, 0.25) for name in ("oracle", "category"))
        assert oracle["planned"] == pytest.approx(oracle["delivered"]) and oracle["delivered"] >= router["delivered"]
        assert router["planned_cost"] == pytest.approx(router["budget"]) and router["price_per_dollar"] > 0
        # Fitted on the tasks it is scored on, a category router delivers exactly what it planned.
        assert router["planned"] == pytest.approx(router["delivered"])
        assert router["planned_cost"] == pytest.approx(router["delivered_cost"])
    assert A.plan("category", t, t, "pooled", 0.001) is None


def test_the_shadow_price_is_the_slope_of_the_plan():
    t = noisy(90, 45)
    a, b = (A.plan("category", t, t, "pooled", f) for f in (0.25, 0.2501))
    assert a["price_per_dollar"] == pytest.approx((b["planned"] - a["planned"]) / (b["budget"] - a["budget"]), rel=1e-6)


def test_a_group_that_is_divided_is_divided_at_random():
    x = np.array([[1.0, 0], [1, 0], [0.5, 0.5], [0, 1], [0, 1]])
    even = A.evenly(x, np.array(["g", "g", "g", "g", "h"]))
    assert even == pytest.approx(np.array([[0.625, 0.375]] * 4 + [[0, 1]]))


# Two paths


@pytest.mark.parametrize("share", [0.30, 0.05])
def test_the_fast_sums_give_what_gate_1s_functions_give(share):
    """At 5% some categories have no fitted task, so the fallback to the overall mean is compared too."""
    t = noisy()
    masks = R.split_masks(t.family, range(6), share)
    if share < 0.1:
        assert any(set(t.category[~m]) - set(t.category[m]) for m in masks)
    scored = A.score_splits(t, masks, ASKED, MENU, workers=1)
    assert A.check_paths(t, masks, scored, MENU) < 1e-11
    wrong = {q: [{**r, "gain": [g and g + 0.001 for g in r["gain"]]} for r in rows] for q, rows in scored.items()}
    assert A.check_paths(t, masks, wrong, MENU) > 0.0009


# The interval


def test_the_seed_fixes_the_interval_and_the_workers_do_not_matter():
    t = noisy()
    p = Pipeline(t, MENU, ASKED[:3], seed=608)
    one, two = R.bootstrap(p, 45, workers=1), R.bootstrap(p, 45, workers=2)
    assert one.shape == (45, 3, 3, len(FRACTIONS)) and np.array_equal(one, two, equal_nan=True)
    assert not np.array_equal(one, R.bootstrap(replace(p, seed=609), 45, workers=1), equal_nan=True)
    assert np.array_equal(one[:20], R.bootstrap(p, 20, workers=1), equal_nan=True)  # more resamples keep the first ones


def test_a_resample_keeps_family_sizes_and_never_fits_a_task_that_it_scores():
    t = noisy()
    fit, out = R.resampled_sides(t.family, 0.30, np.random.default_rng(1))
    assert not (fit * out).any() and np.array_equal((fit + out)[0], (fit + out)[7])
    times = (fit + out)[0]
    for f, n in (("mmlu_pro", 120), ("livecodebench", 60)):
        assert times[t.family == f].sum() == n
        assert 0.2 < fit[:, t.family == f].sum(1).mean() / n < 0.4
    assert times.max() > 1  # some tasks were drawn twice, and their copies stay on one side
    loose_fit, loose_out = R.resampled_sides(t.family, 0.30, np.random.default_rng(1), together=False)
    assert (loose_fit * loose_out).any() and np.array_equal((loose_fit + loose_out)[0], times)


def test_the_interval_takes_its_width_from_the_resamples_and_its_center_from_the_estimate():
    draws = np.r_[np.arange(1, 1001) / 1000 - 0.1, np.nan]  # their mean is 0.4005
    found = R.interval(draws, 0.5)
    assert found["raw_low"] == pytest.approx(-0.074025) and found["raw_high"] == pytest.approx(0.875025)
    assert found["shift"] == pytest.approx(0.0995) and found["missing"] == pytest.approx(1 / 1001)
    assert found["low"] == pytest.approx(0.025475) and found["high"] == pytest.approx(0.974525)
    assert R.interval(np.array([np.nan]), 0.5)["low"] is None and R.interval(draws, None)["low"] is None


def test_the_cold_start_fits_on_calibration_tasks_alone():
    """The calibration tasks say that the cheap option is fine on hard tasks. The router believes them and loses."""
    ev, cal = two_kinds(), two_kinds(100)
    misled = replace(cal, Q=np.c_[np.ones(100), cal.category == "mmlu_pro:easy"].astype(float))
    both, is_cal = A.cold_table(misled, ev)
    menu = {"m": (("cheap", "dear"), "dear")}
    q = Question("m", "category", "mmlu_pro")
    got = A.score_splits(both, is_cal[None], [q], menu, workers=1)[q][0]
    assert got["router"][FULL] == pytest.approx(0.5) and got["mix"][FULL] == pytest.approx(1)
    honest = A.score_splits(A.cold_table(cal, ev)[0], is_cal[None], [q], menu, workers=1)[q][0]
    assert honest["gain"][HALF] == pytest.approx(1 / 6)
    draws = R.bootstrap(Pipeline(both, menu, (q,), 608, calibration=is_cal), 30, workers=1)
    assert (draws[:, 0, 2, FULL] < -0.3).all()
    row = A.cold_headline(misled, ev, q, menus=menu, resamples=30, workers=1)[1]  # at half of the dear option's cost
    assert row["gain"]["mean"] == pytest.approx(got["gain"][HALF]) and row["interval"]["high"] < 0
    assert (row["fitted_tasks"], row["tasks"]) == (100, 200)


def test_shuffled_categories_give_no_gain():
    t = two_kinds(400)
    menu = {"claude5": (("cheap", "dear"), "dear")}
    q = Question("claude5", "category", "mmlu_pro")
    real = A.headline_of(t, q, menus=menu, resamples=30, workers=1)[1]
    assert real["gain"]["mean"] > 0.15 and real["interval"]["low"] > 0.1 and real["fitted_tasks"] == 120
    control = A.shuffled_control(t, q, menus=menu)[1]["gain"]
    assert abs(control["mean"]) < 0.02


# The oracle on two samples


def test_an_oracle_built_on_one_answer_loses_its_luck_on_the_next():
    """Two options at the same price. Task by task: right on x, y, both, neither. The second answers differ on two."""
    first = np.array([[1, 0], [0, 1], [1, 1], [0, 0]], float)
    second = np.array([[1, 0], [1, 0], [1, 1], [0, 1]], float)
    t = Table(("x", "y"), 1, first, np.ones((4, 2)), np.full(4, "mmlu_pro"), np.full(4, "mmlu_pro:a"))
    found = A.on_two_samples(t, replace(t, Q=second), "mmlu_pro", 1.0)
    assert (found["oracle"]["first"], found["oracle"]["second"]) == (0.75, 0.5)  # y for task 2 was luck
    assert found["mix"]["first"] == found["category"]["first"] == 0.5
    assert found["oracle"]["second_cost_share"] == pytest.approx(1)


def test_the_luck_of_coin_flips_is_known():
    """Two coins per task: the better of two first flips is right 3 times in 4, and the same choice then 1 in 2."""
    rng = np.random.default_rng(5)
    flips = (rng.random((2, 20_000, 2)) < 0.5).astype(float)
    t = Table(("x", "y"), 1, flips[0], np.ones((20_000, 2)), np.full(20_000, "mmlu_pro"), np.full(20_000, "mmlu_pro:a"))
    found = A.on_two_samples(t, replace(t, Q=flips[1]), "mmlu_pro", 1.0)
    choice = np.where(flips[0][:, 1] > flips[0][:, 0], 1, 0)
    assert found["oracle"]["first"] == pytest.approx(flips[0].max(1).mean())
    assert found["oracle"]["second"] == pytest.approx(flips[1][np.arange(20_000), choice].mean())
    assert found["oracle"]["drop"] == pytest.approx(0.25, abs=0.02)
    assert found["category"]["drop"] == pytest.approx(0, abs=0.02)


def test_two_sample_rows_have_paired_intervals():
    first, second = noisy(60, 40, seed=1), noisy(60, 40, seed=1)
    second = replace(second, Q=np.where(np.random.default_rng(2).random(second.Q.shape) < 0.1, 1 - second.Q, second.Q))
    rows = A.two_samples(first, second, resamples=25, workers=1)
    assert len(rows) == 3 * 5 * 3
    row = next(r for r in rows if (r["workload"], r["budget"], r["policy"]) == ("pooled", 0.5, "oracle"))
    assert row["drop"] == pytest.approx(row["first"] - row["second"])
    assert row["drop_interval"]["low"] <= row["drop"] <= row["drop_interval"]["high"]


def test_the_best_mix_as_shares_of_traffic():
    single = np.array([[1.0, 0.5], [2.0, 0.55], [3.0, 0.9], [4.0, 0.8]])  # the last one is dearer and worse
    assert A.mix_of_two(single, 2.0) == pytest.approx([0.5, 0, 0.5, 0])
    assert A.mix_of_two(single, 1.0) == pytest.approx([1, 0, 0, 0])
    assert A.mix_of_two(single, 9.0) == pytest.approx([0, 0, 1, 0]) and A.mix_of_two(single, 0.9) is None


# Whole tables


def test_every_workload_menu_protocol_router_and_budget_has_a_row():
    ev, cal = noisy(seed=3), noisy(40, 30, seed=4)
    menus = {"claude5": MENU["all"], "claude3": MENU["two"]}
    found = A.frontiers(cal, ev, menus=menus, resamples=12, workers=1)
    assert len(found["rows"]) == 3 * 2 * 2 * 3 * 5 and found["largest_path_difference"] < 1e-11
    row = {(r["workload"], r["menu"], r["protocol"], r["router"], r["budget"]): r for r in found["rows"]}
    a = row["pooled", "claude5", "60_splits", "category", 0.5]
    assert a["gain"] == pytest.approx(a["quality"] - a["mix"]) == pytest.approx(a["gain_spread"]["mean"])
    assert a["gain_interval"]["low"] < a["gain"] < a["gain_interval"]["high"] and a["gain_spread"]["splits"] == 60
    assert row["pooled", "claude5", "60_splits", "oracle", 0.5]["quality"] >= a["quality"]
    assert row["pooled", "claude5", "60_splits", "category", 0.05]["feasible"] in (True, False)
    assert {(c["workload"], c["protocol"], c["router"]) for c in found["curves"]} == {
        (w, p, r) for w in R.WORKLOADS for p in ("60_splits", "cold_start") for r in A.POLICIES}

    extra = {(r["workload"], r["protocol"], r["budget"]): r for r in A.menu_gain(found)}
    both = extra["pooled", "60_splits", 0.5]
    b = row["pooled", "claude3", "60_splits", "category", 0.5]
    assert both["router_gain"] == pytest.approx(a["quality"] - b["quality"]) and both["mix_gain"] >= 0

    curse, picks = A.planned_and_delivered(cal, ev, menus=menus)
    assert len(curse) == 3 * 2 * 5 * 2 and {p["budget"] for p in picks} == {0.25, 0.5}
    assert all(sum(p["shares"].values()) == pytest.approx(1) for p in picks)
    prices = [p for p in A.shadow_prices(ev, menus) if p["feasible"] and p["workload"] == "pooled"]
    slopes = [p["points_per_dollar"] for p in prices]
    assert slopes == sorted(slopes, reverse=True)  # each extra dollar buys less than the one before
    for p in prices:
        if p["usd_per_extra_right_answer"]:
            assert p["usd_per_extra_right_answer"] * p["points_per_dollar"] == pytest.approx(100)


def test_the_learning_curve_has_every_share_and_both_routers(monkeypatch):
    monkeypatch.setattr(A, "HEADLINE", Question("claude5", "category", "pooled"))
    rows = A.learning_curve(noisy(), menus={"claude5": MENU["all"]}, resamples=4, workers=1)
    assert [(r["share"], r["router"], r["budget"]) for r in rows[:4]] == [
        (0.02, "family", 0.25), (0.02, "family", 0.5), (0.02, "category", 0.25), (0.02, "category", 0.5)]
    assert len(rows) == 5 * 2 * 2 and [r["fitted_tasks"] for r in rows[::4]] == [3, 9, 18, 54, 90]


def test_the_interval_narrows_with_the_square_root_of_the_tasks(monkeypatch):
    monkeypatch.setattr(A, "HEADLINE", Question("all", "category", "pooled"))
    t = noisy(1200, 300)
    order = np.r_[np.arange(1200), np.arange(300)]
    found = A.precision(t, order, (300, 1200), menus=MENU, resamples=200, workers=1)
    width = {(r["mmlu_pro_tasks"], r["budget"]): r["half_width"] for r in found}
    assert [(r["mmlu_pro_tasks"], r["expected"]) for r in found] == [
        (300, False), (300, False), (1200, False), (1200, False), (11904, True), (11904, True)]
    for b in (A.FIRST, A.SECOND):
        assert 0.35 < width[1200, b] / width[300, b] < 0.75  # a half, if nothing but the number of tasks matters
        assert width[11904, b] == pytest.approx(width[1200, b] * (1200 / 11904) ** 0.5)
    assert not [r for r in found if "gain" in r]
