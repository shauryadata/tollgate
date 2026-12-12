"""Checks on the committed results files. Each test skips when its file has not been built."""

import importlib.util

import pandas as pd
import pytest

from tollgate import results
from tollgate.paths import FIGURES as FIGURES_DIR
from tollgate.paths import RESULTS, ROOT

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
    r = load("sensitivity")
    s = r["summary"]
    assert s["max_closest_rel_error_where_budget_binds"] < 1e-8
    assert s["all_kink_prices_inside_interval"] and s["all_kink_solutions_pass_kkt"]
    # The price is 0 exactly from the recorded budget on.
    for c in r["curves"]:
        free = c["budget_fraction_where_price_reaches_0"]
        for p in c["points"]:
            assert (p["price"] == 0) == (p["budget_fraction"] >= free), (c["kind"], p)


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
    # The Polyak iterates in dollars are the normalized ones divided by the unit, so the two runs must report
    # the same price once the dollar price is converted.
    rows = r["subgradient"]
    for raw in (x for x in rows if x["step"] == "polyak" and x["units"] == "raw"):
        norm = next(x for x in rows if x["step"] == "polyak" and x["units"] == "normalized"
                    and x["kind"] == raw["kind"] and x["budget_fraction"] == raw["budget_fraction"])
        for key in ("price_at_best_normalized", "max_price_normalized"):
            assert raw[key] == pytest.approx(norm[key], rel=1e-6), (raw["kind"], raw["budget_fraction"], key)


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


SEEDS = ("608", "609", "610", "611", "612")
PREDICTORS = ("task-mean", "ridge text+task", "ridge text")


def test_predictors():
    r = load("predictors")
    assert set(r["seeds"]) == set(SEEDS)
    alphas = r["alphas_tried"]
    for rec in r["seeds"].values():
        for key in ("ridge_text_task", "ridge_text"):
            # the chosen penalties sit inside the grid, not at its edge
            assert alphas[0] < rec[key]["alpha_quality"] < alphas[-1]
            assert alphas[0] < rec[key]["alpha_log_cost"] < alphas[-1]
        assert rec["ridge_text_task"]["test_quality_rmse"] < rec["task_mean"]["test_quality_rmse"]


def test_frontier_routerbench():
    r = load("frontier_routerbench")
    for seed in SEEDS:
        rec = r["seeds"][seed]
        assert rec["oracle"]["saving_at_reference_quality_pct"] > 97
        for p in PREDICTORS:
            for f in ("5pct", "10pct", "25pct"):
                assert rec[p][f"gain_over_single_mix_at_{f}"] > 0
    step2 = r["compared_with_step2"]
    assert abs(step2["task-mean"]["now"]["saving_at_reference_quality_pct"]
               - step2["task-mean"]["step2"]["saving_vs_best_single_pct"]) < 1e-9
    assert abs(step2["oracle"]["now"]["max_quality"] - step2["oracle"]["step2"]["max_q"]) < 1e-12
    # the saving at GPT-4 quality is fragile: it moves by more than 10 points across seeds
    spread = r["seed_spread"]["task-mean"]["saving_at_reference_quality_pct"]
    assert spread["max"] - spread["min"] > 10


def test_bootstrap_routerbench():
    r = load("bootstrap_routerbench")
    assert r["reps"] == 1000
    for p in PREDICTORS:
        s = r["stats"][p]
        for k in ("quality_at_25pct", "gain_over_single_mix_at_25pct"):
            lo, hi = s[k]["ci95_defined"]
            assert lo <= s[k]["point"] <= hi
        assert s["gain_over_single_mix_at_25pct"]["ci95_defined"][0] > 0
    paired = r["paired_differences"]["ridge text+task minus task-mean: quality_at_25pct"]
    assert paired["ci95"][0] > 0


def test_bank():
    r = load("bank")
    step2 = results.read("reproduction")["bank_60_split_means"]
    six = r["sixty_splits"]
    assert abs(six["family"]["single_mix_quality_at_50pct"]["mean"] - step2["single_mix_q_half"]) < 1e-9
    assert abs(six["oracle"]["max_quality"]["mean"] - step2["oracle_q"]) < 1e-9
    assert abs(six["family"]["quality_at_50pct"]["mean"] - step2["router_q_half"]) < 1e-4
    for row in r["splits"]:
        for lab in ("family", "category"):
            assert row["oracle"]["max_quality"] >= row[lab]["max_quality"]
    diag = r["cold_start"]["family_router_at_price_0"]["by_family"]["mmlu_pro"]
    assert set(diag["tied_at_top_in_calibration"]) == {"deepseek-v4-flash", "glm-5-3-flash"}
    assert diag["chosen_at_price_0"] == "glm-5-3-flash"


def test_optimizers_curse():
    r = load("optimizers_curse")
    for rec in r["seeds"].values():
        for v in rec["oracle"].values():
            assert abs(v["gap"]) < 1e-12
    s = r["summary"]
    for f in ("0.05", "0.1"):
        assert s["ridge text+task"][f]["base"]["gap"]["min"] > 0
    # neither fix moves mean delivered quality by more than 0.2 points
    for p in PREDICTORS:
        for f in ("0.05", "0.1", "0.25"):
            for fix in ("lcb", "shrink"):
                assert abs(s[p][f][fix]["delivered_change"]["mean"]) < 0.002
    cold = r["bank"]["cold_start"]["family"]["0.5"]
    assert cold["gap"] > 0.04


def test_ridge_penalty_check():
    r = load("ridge_penalty_check")["results"]
    for v in r.values():
        for k in ("max_quality", "quality_at_5pct", "quality_at_10pct", "quality_at_25pct"):
            assert abs(v[k]["alpha1_deterministic_vocabulary"] - v[k]["step2_alpha1_sklearn_vocabulary"]) < 0.002
            assert v[k]["step5_alpha_chosen"] > v[k]["alpha1_deterministic_vocabulary"] + 0.01


def test_interior_point():
    r = load("interior_point")
    s = r["summary"]
    assert s["every_centre_centred"] and s["every_gap_within_bound"] and s["every_sandwich_holds"]
    assert s["final_gap_bound"] <= s["default_eps"] * (1 + 1e-9)
    assert 0 <= -s["barrier_objective_minus_highs"] <= s["final_gap_bound"]
    assert s["barrier_price_rel_diff"] < 1e-5 and s["max_abs_objective_minus_highs_other_solvers"] < 1e-8
    # The gap over its bound approaches the share of inequalities that are tight at the limit.
    assert abs(s["final_gap_over_bound"] - s["predicted_gap_over_bound"]) < 1e-3
    v = s["vanishing"]
    assert v["smallest_other_x_times_t"] > 1e3 * v["largest_vanishing_x_times_t"]
    # The default stopping bound is one at which every recorded instance is still accurate.
    assert all(c["accurate_down_to_gap_bound"] <= s["default_eps"] * (1 + 1e-9) for c in r["limits"])


FIGURES = ("fig1_routerbench_frontier", "fig2_bank_frontier", "fig3_dual_function", "fig4_subgradient",
           "fig5_shadow_price", "fig6_scaling", "fig7_optimizers_curse", "fig8_caps", "fig9_toy",
           "fig10_central_path")


@pytest.mark.parametrize("name", FIGURES)
def test_figure(name):
    from PIL import Image

    png, csv = FIGURES_DIR / f"{name}.png", FIGURES_DIR / f"{name}.csv"
    if not png.exists():
        pytest.skip(f"figures/{name}.png not built, run make ee608")
    with Image.open(png) as im:
        assert [round(d) for d in im.info["dpi"]] == [300, 300]
        assert min(im.size) >= 1000
    assert len(pd.read_csv(csv)) > 0


def numbers_module():
    spec = importlib.util.spec_from_file_location("numbers_doc", ROOT / "experiments" / "21_numbers.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_numbers_doc_is_current():
    """docs/ee608/NUMBERS.md must be what experiments/21_numbers.py writes from the current results."""
    doc = ROOT / "docs" / "ee608" / "NUMBERS.md"
    if not doc.exists():
        pytest.skip("docs/ee608/NUMBERS.md not built, run make ee608")
    assert numbers_module().render() == doc.read_text(), "NUMBERS.md is stale, run experiments/21_numbers.py"


def test_report_tables_are_current():
    """The two generated tables in the Gate 1 report must match the current results."""
    report = ROOT / "docs" / "gates" / "GATE-1-REPORT.md"
    if not report.exists():
        pytest.skip("no Gate 1 report in this copy")
    text = report.read_text()
    assert "<!-- step2 table start -->" in text and "<!-- numbers table start -->" in text
    assert numbers_module().report_with_tables(text) == text, "report tables are stale, run experiments/21_numbers.py"

