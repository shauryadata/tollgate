"""Checks on the committed results files. Each test skips when its file has not been built."""

import pytest

from tollgate import results
from tollgate.paths import RESULTS

pytestmark = pytest.mark.results


def load(name: str) -> dict:
    if not (RESULTS / f"{name}.json").exists():
        pytest.skip(f"results/{name}.json not built, run make ee608")
    return results.read(name)


def test_solver_agreement():
    s = load("solver_agreement")["summary"]
    assert s["all_lp_solutions_pass_kkt"]
    assert s["bisection"]["max_abs_objective_minus_highs"] < 1e-9
    assert s["bisection"]["max_price_rel_diff_binding"] < 1e-9
    assert s["subgradient_polyak"]["max_abs_objective_minus_highs"] < 1e-9
    assert s["clarabel"]["max_abs_objective_minus_highs"] < 1e-6
    assert s["clarabel"]["max_price_rel_diff_binding"] < 1e-5
    assert s["max_split_queries_highs"] <= 1 and s["max_split_queries_bisection"] <= 1


def test_duality():
    s = load("duality")["summary"]
    assert s["weak_duality_holds_everywhere"]
    assert s["max_abs_strong_gap"] < 1e-10
    assert s["min_second_difference"] > -1e-12


def test_brute_force():
    r = load("brute_force")
    s = r["summary"]
    assert s["all_checks_pass"] and s["violations"] == 0
    assert s["max_rounding_loss_queries"] <= 1 + 1e-9
    assert s["by_type"]["grouped"]["rule_gap_queries"]["max"] > 1
    gap2 = next(x for x in r["routerbench_rule_gap"] if x["kind"] == "oracle" and x["budget_fraction"] == 0.02)
    assert 1.5 < gap2["rule_gap_queries"] < 3


def test_random_properties():
    s = load("random_properties")["summary"]
    assert s["all_properties_hold"] and s["sharper_bound_violations"] == 0
    assert s["max_splits_no_caps"] <= 1


def test_sensitivity():
    s = load("sensitivity")["summary"]
    assert s["max_closest_rel_error_where_budget_binds"] < 1e-8
    assert s["all_kink_prices_inside_interval"] and s["all_kink_solutions_pass_kkt"]


def test_scaling():
    r = load("scaling")
    g = r["summary"]["growth_exponent"]
    assert g["highs_0.05"] > g["dual_exact_0.05"]
    assert r["summary"]["max_abs_objective_diff"] < 1e-6
    assert r["sizes"][-1] == 10950


def test_numerics():
    r = load("numerics")
    s = r["summary"]
    assert s["subgradient_raw_equals_normalized_max_gap_diff"]["polyak"] < 1e-9
    assert s["clarabel_forms"]["total"]["kkt_passed_1e-6"] == s["clarabel_forms"]["total"]["instances"]
    assert s["tie_epsilon"]["mean_cost_at_price_0_legacy"] >= s["tie_epsilon"]["mean_cost_at_price_0_exact"]


def test_infeasibility():
    s = load("infeasibility")["summary"]
    assert s["all_cases_correct"] and s["all_bad_inputs_rejected"]


def test_caps():
    s = load("caps")["summary"]
    assert s["all_kkt_pass"] and s["lp_beats_greedy_everywhere"]
    assert s["matches_feasibility"]["max_abs_diff_lp_q_raw_units"] < 1e-12
    assert s["matches_feasibility"]["max_abs_diff_greedy_q"] < 1e-12


def test_toy():
    s = load("toy")["summary"]
    assert s["frontier_matches_closed_form"] and s["all_kkt_pass"]
    lo, hi = s["budget_11_price_interval"]
    assert all(lo - 1e-7 <= v <= hi + 1e-7 for v in s["budget_11_prices"].values())
    assert all(abs(v - 1.85) < 1e-6 for v in s["budget_15_5_total_quality"].values())
