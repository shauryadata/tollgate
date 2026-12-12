"""Write docs/ee608/NUMBERS.md from the results files, and the two generated tables in the gate report.

Nothing here computes a result. Each row reads one value by its file and key, so the doc cannot drift
from the results. tests/test_results.py fails if the committed doc is out of date.
"""

import math
import re

from tollgate import results
from tollgate.paths import ROOT

OUT = ROOT / "docs" / "ee608" / "NUMBERS.md"
REPORT = ROOT / "docs" / "gates" / "GATE-1-REPORT.md"


def pct(d):
    return lambda v: f"{100 * v:.{d}f}%"


def pts(d):
    return lambda v: f"{100 * v:+.{d}f} points"


def size(d):
    """Points without a sign, for spreads and amounts given up."""
    return lambda v: f"{100 * v:.{d}f} points"


def pctv(d):
    return lambda v: f"{v:.{d}f}%"


def fixed(d):
    return lambda v: f"{v:.{d}f}"


def sig(n, prefix=""):
    def f(v):
        decimals = max(n - 1 - math.floor(math.log10(abs(v))), 0) if v else n - 1
        return f"{prefix}{v:,.{decimals}f}"
    return f


def sci(v):
    return f"{v:.1e}"


def integer(v):
    return f"{v:,.0f}"


def yes(v):
    return "yes" if v else "no"


def seconds(v):
    return f"{v:.1f} s"


def millis(v):
    return f"{1000 * v:.1f} ms"


def times(v):
    return f"{v:,.0f} times"


def count(v):
    return f"{len(v):,}"


def text(v):
    return ", ".join(map(str, v)) if isinstance(v, list) else str(v)


def shares(v):
    share, models = v
    return ", ".join(f"{m} {x:.0%}" for m, x in zip(models, share, strict=True) if x >= 0.005)


def pair(f):
    return lambda v: "[" + ", ".join("not defined" if x is None else f(x) for x in v) + "]"


def every(f):
    return lambda v: f"{f(v[0])} on every seed" if len(set(v)) == 1 else ", ".join(f(x) for x in v)


def affine(v):
    constant, a, b = v
    return f"{constant:g} + {a:g}a + {b:g}b"


def point(v):
    return f"({v[0]:g}, {v[1]:g})"


def points(v):
    return ", ".join(point(p) for p in v)


def machine(env):
    return f"{env['cpu']} ({env['system']}, {env['machine']})"


USD = sig(3, "$")
RB = "frontier_routerbench"
IP = "interior_point"
TM = "rows[kind=task-mean,budget_fraction={}]"
ORC = "rows[kind=oracle,budget_fraction={}]"
SUB = "subgradient[kind=task-mean,budget_fraction=0.05,units={},step={}]"
CAP = "rows[predictor=task-mean,budget_fraction={}]"
CURSE = "summary/{}/{}/{}"

# Each section is a list of tables. A table is (heading, [(label, file, key, format), ...]), with an
# optional note under it: a sentence, or a function that builds one from the results files.
SECTIONS = [
    ("Problem Description", [
        ("RouterBench (11 models, one quality score and one dollar cost per query and model)", [
            ("Models", "reproduction", "routerbench_single_models", count),
            ("Queries used to fit predictors (split seed 608)", "reproduction", "routerbench_split/train", integer),
            ("Held-out queries scored", "reproduction", "routerbench_split/test", integer),
            ("GPT-4 mean quality on held-out queries", "reproduction",
             "routerbench_single_models/gpt-4-1106-preview/quality", pct(1)),
            ("GPT-4 mean cost per query", "reproduction", "routerbench_single_models/gpt-4-1106-preview/cost", USD),
            ("Mistral 7B (cheapest) mean quality", "reproduction", "routerbench_single_models/mistral-7b-chat/quality",
             pct(1)),
            ("Mistral 7B mean cost per query", "reproduction", "routerbench_single_models/mistral-7b-chat/cost", USD),
            ("Yi 34B mean quality", "reproduction", "routerbench_single_models/Yi-34B-Chat/quality", pct(1)),
            ("Yi 34B mean cost per query", "reproduction", "routerbench_single_models/Yi-34B-Chat/cost", USD),
            ("Claude v2 mean quality (costs more than Yi 34B and scores lower)", "reproduction",
             "routerbench_single_models/claude-v2/quality", pct(1)),
            ("Claude v2 mean cost per query", "reproduction", "routerbench_single_models/claude-v2/cost", USD),
            ("Best single model on held-out queries", RB, "primary/best_single_model", text),
            ("Oracle (each query to its best model) mean quality", RB, "primary/oracle/max_quality", pct(1)),
            ("Oracle mean cost per query at that quality", RB, "primary/oracle/cost_at_max_quality", USD),
        ]),
        ("LLM Routing Response Bank", [
            ("Reference model", "bank", "reference_model", text),
            ("Models", "bank", "cold_start/single_models", count),
            ("Held-out tasks in each random split", "bank", "splits[split=0]/held_out", integer),
            ("Reference mean quality (mean of 60 splits)", "bank", "sixty_splits/reference_quality_mean", pct(1)),
            ("Reference mean cost per task (mean of 60 splits)", "bank", "sixty_splits/reference_cost_mean", USD),
            ("Cold start: calibration tasks used to fit", "bank", "calibration_tasks", integer),
            ("Cold start: evaluation tasks scored", "bank", "evaluation_tasks", integer),
            ("Oracle mean quality (mean of 60 splits)", "bank", "sixty_splits/oracle/max_quality/mean", pct(1)),
        ]),
        ("Setup behind the numbers", [
            ("RouterBench split seeds (the first is the primary split)", RB, "meta/seeds/routerbench_splits", text),
            ("Queries in the LP checks, a sample of the held-out set", "duality", "n", integer),
            ("Sizes in the solver comparison", "solver_agreement", "sizes", lambda v: ", ".join(f"{x:,}" for x in v)),
            ("Budgets in the solver comparison, as shares of GPT-4's mean cost", "solver_agreement",
             "budget_fractions", lambda v: ", ".join(f"{x:.0%}" for x in v)),
            ("Subgradient iterations in the solver comparison (Polyak, diminishing)", "solver_agreement",
             "iterations", lambda v: f"{v['polyak']:,}, {v['diminishing']:,}"),
            ("Subgradient iterations in the step-size study", "numerics",
             f"{SUB.format('raw', 'diminishing a=1')}/iterations", integer),
            ("Timing runs per size (the median is reported)", "scaling", "repeats", integer),
            ("Bootstrap resamples", "bootstrap_routerbench", "reps", integer),
            ("Bootstrap seed", "bootstrap_routerbench", "meta/seeds/bootstrap", text),
            ("Traffic cap on GPT-4", "caps", "caps/gpt-4-1106-preview", pct(0)),
            ("Traffic cap on every other model", "caps", "caps/Yi-34B-Chat", pct(0)),
            ("Response bank random splits", "bank", "splits", count),
            ("Share of each task family that fits in a random split (the rest is held out)", "bank", "fit_fraction",
             pct(0)),
            ("Ridge penalties tried", "predictors", "alphas_tried", text),
        ]),
    ]),
    ("Optimization Model", [
        ("Toy instance: two queries, a cheap model (cost 1) and a strong model (cost 10)", [
            ("Plan: both queries on cheap, total quality", "toy", "plans[easy=cheap,hard=cheap]/total_quality",
             fixed(2)),
            ("Plan: hard query on strong, total quality", "toy", "plans[easy=cheap,hard=strong]/total_quality",
             fixed(2)),
            ("Plan: easy query on strong, total quality", "toy", "plans[easy=strong,hard=cheap]/total_quality",
             fixed(2)),
            ("Plan: both on strong, total quality", "toy", "plans[easy=strong,hard=strong]/total_quality", fixed(2)),
            ("Budget 11: LP optimum (a whole plan)", "toy", "budgets/11.0/solvers/highs/total_quality", fixed(2)),
            ("Budget 11: every price in this interval is optimal", "toy", "budgets/11.0/expected/price_interval",
             pair(fixed(4))),
            ("Budget 11: price HiGHS returns", "toy", "budgets/11.0/solvers/highs/price", fixed(4)),
            ("Budget 11: price bisection returns", "toy", "budgets/11.0/solvers/bisection/price", fixed(4)),
            ("Budget 15.5: LP optimum (easy query split)", "toy", "budgets/15.5/solvers/highs/total_quality",
             fixed(2)),
            ("Budget 15.5: share of the easy query on the strong model", "toy", "budgets/15.5/expected/x_easy_strong",
             fixed(2)),
            ("Budget 15.5: the unique optimal price", "toy", "budgets/15.5/solvers/highs/price", fixed(4)),
        ]),
        ("Toy instance as a picture (figure 11): a and b are the strong model's shares of the easy and hard query", [
            ("Total cost of a plan", "toy", tuple(f"share_plane/total_cost/{k}" for k in ("constant", "a", "b")),
             affine),
            ("Total quality of a plan", "toy", tuple(f"share_plane/total_quality/{k}" for k in ("constant", "a", "b")),
             affine),
            ("Budget 11: corners of the feasible set", "toy", "share_plane/budgets/11.0/corners", points),
            ("Budget 11: best plan (a, b)", "toy", "share_plane/budgets/11.0/optimum", point),
            ("Budget 15.5: corners of the feasible set", "toy", "share_plane/budgets/15.5/corners", points),
            ("Budget 15.5: best plan (a, b)", "toy", "share_plane/budgets/15.5/optimum", point),
            ("The best plan is a corner of the feasible set, and every solver finds it", "toy",
             ("share_plane/budgets/11.0/optimum_is_a_corner", "share_plane/budgets/15.5/optimum_is_a_corner",
              "share_plane/budgets/11.0/solvers_agree_on_optimum",
              "share_plane/budgets/15.5/solvers_agree_on_optimum"), lambda v: yes(all(v))),
        ]),
        ("Size, feasibility and the structure of the optimum", [
            ("LP variables at 10,950 queries and 11 models", "scaling", "rows[n=10950,budget_fraction=0.05]/variables",
             integer),
            ("Cheapest plan (feasibility threshold), mean cost per query, 3,000 queries", "infeasibility",
             "summary/cheapest_plan_dollars", USD),
            ("Cheapest plan as a share of GPT-4's mean cost", "infeasibility", "summary/cheapest_plan_fraction_of_gpt4",
             pct(2)),
            ("Cheapest plan when the three cheapest models are capped at 0", "infeasibility",
             "summary/capped_floor_dollars", USD),
            ("Most queries split between models at an LP optimum, no caps (theory: 1)", "solver_agreement",
             "summary/max_split_queries_highs", integer),
            ("Most split queries, random instances with caps (theory: 1 + binding caps)", "random_properties",
             "summary/max_splits_with_caps", integer),
            ("Most binding caps on those instances", "random_properties", "summary/max_caps_binding", integer),
            ("Largest rounding loss, in queries (theory: below 1, so at most 1/N in mean quality)", "brute_force",
             "summary/max_rounding_loss_queries", fixed(3)),
        ]),
    ]),
    ("Proposed Solution", [
        ("Optimal price and value from the dual (3,000 queries, prices in both units)", [
            ("Task-type predictions, budget 2%: best quality f*", "duality", f"{TM.format(0.02)}/f_star", pct(2)),
            ("Task-type predictions, budget 2%: price, normalized", "duality", f"{TM.format(0.02)}/price_highs",
             fixed(3)),
            ("Task-type predictions, budget 2%: price, raw", "duality", f"{TM.format(0.02)}/price_highs_raw", sig(4)),
            ("Task-type predictions, budget 5%: best quality f*", "duality", f"{TM.format(0.05)}/f_star", pct(2)),
            ("Task-type predictions, budget 5%: price, normalized", "duality", f"{TM.format(0.05)}/price_highs",
             fixed(3)),
            ("Task-type predictions, budget 5%: price, raw", "duality", f"{TM.format(0.05)}/price_highs_raw", sig(4)),
            ("Task-type predictions, budget 10%: best quality f*", "duality", f"{TM.format(0.1)}/f_star", pct(2)),
            ("Task-type predictions, budget 10%: price, normalized", "duality", f"{TM.format(0.1)}/price_highs",
             fixed(3)),
            ("Task-type predictions, budget 10%: price, raw", "duality", f"{TM.format(0.1)}/price_highs_raw", sig(4)),
            ("Task-type predictions, budget 25%: best quality f*", "duality", f"{TM.format(0.25)}/f_star", pct(2)),
            ("Task-type predictions, budget 25%: price, normalized", "duality", f"{TM.format(0.25)}/price_highs",
             fixed(3)),
            ("Task-type predictions, budget 25%: price, raw", "duality", f"{TM.format(0.25)}/price_highs_raw",
             sig(4)),
            ("True quality (oracle), budget 5%: best quality f*", "duality", f"{ORC.format(0.05)}/f_star", pct(2)),
            ("True quality (oracle), budget 5%: price, normalized", "duality", f"{ORC.format(0.05)}/price_highs",
             fixed(3)),
            ("True quality (oracle), budget 5%: price, raw", "duality", f"{ORC.format(0.05)}/price_highs_raw", sig(4)),
            ("True quality (oracle), budget 10%: price (budget does not bind)", "duality",
             f"{ORC.format(0.1)}/price_highs", fixed(3)),
        ]),
        ("Four ways to solve the same LP (24 instances: 200, 1,000 and 3,000 queries, budgets 2% to 25%)", [
            ("Instances", "solver_agreement", "summary/instances", integer),
            ("Instances where the budget binds", "solver_agreement", "summary/instances_where_budget_binds", integer),
            ("Bisection plus tie fill: largest objective difference from HiGHS", "solver_agreement",
             "summary/bisection/max_abs_objective_minus_highs", sci),
            ("Bisection: largest relative price difference from HiGHS where the budget binds", "solver_agreement",
             "summary/bisection/max_price_rel_diff_binding", sci),
            ("Clarabel (interior point): largest objective difference", "solver_agreement",
             "summary/clarabel/max_abs_objective_minus_highs", sci),
            ("Clarabel: largest relative price difference where the budget binds", "solver_agreement",
             "summary/clarabel/max_price_rel_diff_binding", sci),
            ("Subgradient, Polyak step, 400 iterations: largest gap to the optimum", "solver_agreement",
             "summary/subgradient_polyak/max_abs_objective_minus_highs", sci),
            ("Subgradient, diminishing step, 2,000 iterations: largest gap to the optimum", "solver_agreement",
             "summary/subgradient_diminishing/max_abs_objective_minus_highs", fixed(3)),
        ]),
        ("Projected subgradient on the dual (task-type predictions, budget 5%, 3,000 queries)", [
            ("Polyak step: iterations to a gap below 1e-6", "numerics",
             f"{SUB.format('normalized', 'polyak')}/iterations_to_1e-6", integer),
            ("Diminishing step a/sqrt(k), a = R/G: iterations to a gap below 1e-6", "numerics",
             f"{SUB.format('normalized', 'diminishing a=R/G')}/iterations_to_1e-6", integer),
            ("Bisection on the price: iterations to a gap below 1e-6", "numerics",
             f"{SUB.format('normalized', 'bisection')}/iterations_to_1e-6", integer),
            ("Step a = 1 with normalized costs: iterations to a gap below 1e-6", "numerics",
             f"{SUB.format('normalized', 'diminishing a=1')}/iterations_to_1e-6", integer),
            ("Step a = 1 with costs in dollars: gap left after 5,000 iterations", "numerics",
             f"{SUB.format('raw', 'diminishing a=1')}/gap_final", fixed(3)),
            ("Scaled step, dollars against normalized costs: largest difference in the gap", "numerics",
             "summary/subgradient_raw_equals_normalized_max_gap_diff/diminishing a=feasibility", sci),
        ]),
        ("Solve time on the full held-out set (10,950 queries, budget 5%, median of 3 runs)", [
            ("HiGHS (LP solver)", "scaling", "summary/highs_seconds_at_largest/0.05", seconds),
            ("Clarabel (interior point)", "scaling", "rows[n=10950,budget_fraction=0.05]/clarabel/median_seconds",
             seconds),
            ("Dual: price search, closed-form rule, tie fill", "scaling", "summary/dual_exact_seconds_at_largest/0.05",
             millis),
            ("HiGHS time over dual time at this size", "scaling", "rows[n=10950,budget_fraction=0.05]/"
             "highs_over_dual_exact", times),
            ("Range of that ratio over all sizes and budgets", "scaling", "summary/speedup_range", pair(times)),
            ("Growth exponent of HiGHS time in the number of queries", "scaling", "summary/growth_exponent/highs_0.05",
             fixed(2)),
            ("Growth exponent of Clarabel time", "scaling", "summary/growth_exponent/clarabel_0.05", fixed(2)),
            ("Growth exponent of the dual's time", "scaling", "summary/growth_exponent/dual_exact_0.05", fixed(2)),
            ("Largest objective difference between the methods in these runs", "scaling",
             "summary/max_abs_objective_diff", sci),
        ], lambda read: "These times were measured on an " + machine(read("scaling")["meta"]["environment"])
           + ", the machine named in `scaling` `meta/environment`, and other machines give other times and ratios."),
    ]),
    ("Validating Solution", [
        ("Step 2: the earlier feasibility numbers, recomputed (full table in the gate report)", [
            ("Quantities compared", "reproduction", "rows", count),
            ("All within tolerance", "reproduction", "all_within_tolerance", yes),
            ("Ridge numbers move with the vocabulary tie-break: max quality range", "reproduction_ridge_sensitivity",
             "part_b_range_across_tie_breaks/max_q", pair(pct(2))),
        ]),
        ("Optimality checks", [
            ("Every LP solution passes the KKT conditions (tolerance 1e-6)", "solver_agreement",
             "summary/all_lp_solutions_pass_kkt", yes),
            ("Weak duality holds at every price checked", "duality", "summary/weak_duality_holds_everywhere", yes),
            ("Prices checked per instance", "duality", "summary/prices_checked_per_instance", integer),
            ("Largest strong-duality gap, phi(lambda*) minus f*", "duality", "summary/max_abs_strong_gap", sci),
            ("Smallest second difference of phi on the price grid (zero up to rounding, so convex)", "duality",
             "summary/min_second_difference", sci),
            ("Tiny instances solved by enumerating every whole plan", "brute_force", "summary/tiny_instances",
             integer),
            ("Violations found on them", "brute_force", "summary/violations", integer),
            ("Plain rule without tie fill: worst shortfall, in queries", "brute_force", "summary/max_rule_gap_queries",
             fixed(2)),
            ("Random instances checked for monotonicity and split counts", "random_properties", "summary/instances",
             integer),
            ("Prices checked on them", "random_properties", "summary/prices_checked_total", integer),
            ("Property violations", "random_properties", "summary/monotone_violations", integer),
            ("Shadow price against a finite difference of f*: largest relative error", "sensitivity",
             "summary/max_closest_rel_error_where_budget_binds", sci),
            ("Kinks checked", "sensitivity", "summary/kinks_checked", integer),
            ("Every price at a kink lies between the right and left slopes", "sensitivity",
             "summary/all_kink_prices_inside_interval", yes),
            ("Kinks where HiGHS and bisection return different (both optimal) prices", "sensitivity",
             "summary/kinks_with_distinct_highs_and_bisection_prices", integer),
            ("Infeasible budgets and caps caught, feasible ones passed", "infeasibility", "summary/all_cases_correct",
             yes),
        ]),
        ("Interior-point check: a log-barrier method written by hand (stretch)", [
            ("Held-out queries in the instance", IP, "n_queries", integer),
            ("Models in the instance", IP, "models", text),
            ("Budget, share of GPT-4's mean cost on these queries", IP, "budget_fraction", pct(0)),
            ("Distinct queries among them (task-type predictions make a task's queries identical)", IP,
             "distinct_queries", integer),
            ("Inequality constraints m (one per share x_ij, plus the budget)", IP, "m_inequalities", integer),
            ("Factor by which t grows between centres", IP, "mu", fixed(0)),
            ("Centres on the path", IP, "summary/centres", integer),
            ("Newton steps in total", IP, "summary/newton_steps_total", integer),
            ("Stopping gap bound m/t", IP, "summary/final_gap_bound", sci),
            ("Every centre centred (Newton decrement test passed)", IP, "summary/every_centre_centred", yes),
            ("Gap f* minus f(x(t)) within m/t at every centre", IP, "summary/every_gap_within_bound", yes),
            ("f* <= phi(lambda(t)) <= f(x(t)) + m/t at every centre", IP, "summary/every_sandwich_holds", yes),
            ("Gap at the last centre", IP, "summary/final_gap", sci),
            ("Gap over its bound at the last centre", IP, "summary/final_gap_over_bound", fixed(4)),
            ("Inequalities tight at the limit (shares that vanish, plus the budget)", IP, "summary/vanishing/count",
             integer),
            ("Their share of m, which the gap over its bound approaches", IP, "summary/predicted_gap_over_bound",
             fixed(4)),
            ("Optimal price lambda* from HiGHS, normalized units", IP, "summary/price_star", fixed(4)),
            ("Optimal price lambda* from HiGHS, quality per dollar of mean budget", IP, "summary/price_star_raw",
             sig(4)),
            ("Barrier price at the last centre, relative difference from lambda*", IP,
             "summary/barrier_price_rel_diff", sci),
            ("Clarabel and bisection: largest objective difference from HiGHS", IP,
             "summary/max_abs_objective_minus_highs_other_solvers", sci),
            ("Queries the bisection plan splits", IP, "solvers/bisection/split_queries", integer),
            ("Queries with two positive shares at the barrier's limit (ties spread the split)", IP,
             "summary/vanishing/queries_with_two_positive_shares", integer),
            ("Path accurate down to gap bound: task-type predictions, budget 10%", IP,
             "limits[kind=task-mean,budget_fraction=0.1]/accurate_down_to_gap_bound", sci),
            ("Path accurate down to gap bound: task-type predictions, budget 25%", IP,
             "limits[kind=task-mean,budget_fraction=0.25]/accurate_down_to_gap_bound", sci),
            ("Path accurate down to gap bound: true quality (oracle), budget 5%", IP,
             "limits[kind=oracle,budget_fraction=0.05]/accurate_down_to_gap_bound", sci),
        ]),
        ("Predictors (RouterBench, split seed 608, test RMSE on 0 to 1 quality)", [
            ("Task-type mean: quality RMSE", "predictors", "seeds/608/task_mean/test_quality_rmse", fixed(3)),
            ("Ridge on text and task type: quality RMSE", "predictors", "seeds/608/ridge_text_task/test_quality_rmse",
             fixed(3)),
            ("Ridge on text only: quality RMSE", "predictors", "seeds/608/ridge_text/test_quality_rmse", fixed(3)),
            ("Task-type mean: log-cost RMSE", "predictors", "seeds/608/task_mean/test_log_cost_rmse", fixed(3)),
            ("Ridge on text and task type: log-cost RMSE", "predictors", "seeds/608/ridge_text_task/test_log_cost_rmse",
             fixed(3)),
            ("Ridge penalty for quality, chosen on the validation fold", "predictors",
             "seeds/*/ridge_text_task/alpha_quality", every(fixed(0))),
            ("Ridge penalty for log cost, chosen on the validation fold", "predictors",
             "seeds/*/ridge_text_task/alpha_log_cost", every(fixed(0))),
        ]),
        ("RouterBench held out, split seed 608 (10,950 queries)", [
            ("Task-type router, budget 5% of GPT-4's cost", RB, "primary/task-mean/quality_at_5pct", pct(1)),
            ("Best mix of single models, budget 5%", RB, "primary/task-mean/single_mix_quality_at_5pct", pct(1)),
            ("Task-type router, budget 10%", RB, "primary/task-mean/quality_at_10pct", pct(1)),
            ("Best mix of single models, budget 10%", RB, "primary/task-mean/single_mix_quality_at_10pct", pct(1)),
            ("Task-type router, budget 25%", RB, "primary/task-mean/quality_at_25pct", pct(1)),
            ("Best mix of single models, budget 25%", RB, "primary/task-mean/single_mix_quality_at_25pct", pct(1)),
            ("Task-type router gain over the mix, budget 25%", RB, "primary/task-mean/gain_over_single_mix_at_25pct",
             pts(1)),
            ("Ridge text router, budget 25%", RB, "primary/ridge text+task/quality_at_25pct", pct(1)),
            ("Ridge text router gain over the mix, budget 25%", RB,
             "primary/ridge text+task/gain_over_single_mix_at_25pct", pts(1)),
            ("Oracle, budget 5%", RB, "primary/oracle/quality_at_5pct", pct(1)),
            ("Task-type router, highest quality", RB, "primary/task-mean/max_quality", pct(1)),
            ("Task-type router, saving at GPT-4's quality", RB, "primary/task-mean/saving_at_reference_quality_pct",
             pctv(1)),
            ("Task-type router, saving at 0.5 points below GPT-4", RB,
             "primary/task-mean/saving_at_0.5_points_below_pct", pctv(1)),
            ("Ridge text router, saving at GPT-4's quality", RB,
             "primary/ridge text+task/saving_at_reference_quality_pct", pctv(1)),
            ("Ridge text-only router, saving at GPT-4's quality", RB,
             "primary/ridge text/saving_at_reference_quality_pct", pctv(1)),
            ("Oracle, saving at GPT-4's quality", RB, "primary/oracle/saving_at_reference_quality_pct", pctv(1)),
        ]),
        ("Uncertainty: spread over 5 split seeds (608 to 612)", [
            ("Task-type router, budget 25%: mean", RB, "seed_spread/task-mean/quality_at_25pct/mean", pct(1)),
            ("Task-type router, budget 25%: standard deviation", RB, "seed_spread/task-mean/quality_at_25pct/std",
             size(2)),
            ("Task-type router gain over the mix, budget 25%: mean", RB,
             "seed_spread/task-mean/gain_over_single_mix_at_25pct/mean", pts(1)),
            ("Ridge text router, budget 25%: mean", RB, "seed_spread/ridge text+task/quality_at_25pct/mean", pct(1)),
            ("Ridge text router gain over the mix, budget 25%: mean", RB,
             "seed_spread/ridge text+task/gain_over_single_mix_at_25pct/mean", pts(1)),
            ("Task-type router, saving at GPT-4's quality: mean", RB,
             "seed_spread/task-mean/saving_at_reference_quality_pct/mean", pctv(1)),
            ("Task-type router, saving at GPT-4's quality: standard deviation", RB,
             "seed_spread/task-mean/saving_at_reference_quality_pct/std", pctv(1)),
            ("Task-type router, saving at GPT-4's quality: lowest and highest seed", RB,
             "seed_spread/task-mean/saving_at_reference_quality_pct/values", lambda v: f"{min(v):.1f}% to "
             f"{max(v):.1f}%"),
            ("Ridge text router: seeds where it never reaches GPT-4's quality", RB,
             "seed_spread/ridge text+task/saving_at_reference_quality_pct/seeds_where_undefined", integer),
            ("Oracle saving at GPT-4's quality: standard deviation", RB,
             "seed_spread/oracle/saving_at_reference_quality_pct/std", pctv(2)),
        ]),
        ("Uncertainty: 1,000 bootstrap resamples of the held-out queries (split seed 608, 95% intervals)", [
            ("Task-type router, saving at GPT-4's quality", "bootstrap_routerbench",
             "stats/task-mean/saving_at_reference_quality_pct/ci95_all_reps", pair(pctv(1))),
            ("Ridge text router, saving at GPT-4's quality (a missing saving counts as the worst)",
             "bootstrap_routerbench", "stats/ridge text+task/saving_at_reference_quality_pct/ci95_all_reps",
             pair(pctv(1))),
            ("Ridge text router: share of resamples where it never reaches GPT-4's quality", "bootstrap_routerbench",
             "stats/ridge text+task/saving_at_reference_quality_pct/share_missing", pct(1)),
            ("Ridge text-only router, saving at GPT-4's quality", "bootstrap_routerbench",
             "stats/ridge text/saving_at_reference_quality_pct/ci95_all_reps", pair(pctv(1))),
            ("Oracle, saving at GPT-4's quality", "bootstrap_routerbench",
             "stats/oracle/saving_at_reference_quality_pct/ci95_all_reps", pair(pctv(2))),
            ("Task-type router gain over the mix, budget 25%", "bootstrap_routerbench",
             "stats/task-mean/gain_over_single_mix_at_25pct/ci95_defined", pair(pts(1))),
            ("Ridge text router gain over the mix, budget 25%", "bootstrap_routerbench",
             "stats/ridge text+task/gain_over_single_mix_at_25pct/ci95_defined", pair(pts(1))),
            ("Ridge text minus task-type router, budget 25% (paired)", "bootstrap_routerbench",
             "paired_differences/ridge text+task minus task-mean: quality_at_25pct/ci95", pair(pts(2))),
            ("Ridge text minus task-type router, highest quality (paired)", "bootstrap_routerbench",
             "paired_differences/ridge text+task minus task-mean: max_quality/ci95", pair(pts(2))),
        ]),
        ("Response bank, 60 random splits (mean, with 5th and 95th percentiles)", [
            ("Family router, budget 50% of DeepSeek V4 Pro's cost", "bank", "sixty_splits/family/quality_at_50pct/mean",
             pct(1)),
            ("Family router, budget 50%: 5th and 95th percentiles", "bank", "sixty_splits/family/quality_at_50pct",
             lambda v: f"[{100 * v['p5']:.1f}%, {100 * v['p95']:.1f}%]"),
            ("Best mix of single models, budget 50%", "bank", "sixty_splits/family/single_mix_quality_at_50pct/mean",
             pct(1)),
            ("Family router gain over the mix, budget 50%", "bank",
             "sixty_splits/family/gain_over_single_mix_at_50pct/mean", pts(1)),
            ("Family router saving at 0.5 points below the reference: median", "bank",
             "sixty_splits/family/saving_at_0.5_points_below_pct/median", pctv(1)),
            ("Family router saving at 0.5 points below: 5th and 95th percentiles", "bank",
             "sixty_splits/family/saving_at_0.5_points_below_pct", lambda v: f"[{v['p5']:.1f}%, {v['p95']:.1f}%]"),
            ("Family router saving at the reference's full quality: median (below 0 means it costs more)", "bank",
             "sixty_splits/family/saving_at_reference_quality_pct/median", pctv(1)),
            ("Splits where the family router reaches the reference's quality at all", "bank",
             "sixty_splits/family/saving_at_reference_quality_pct/share_defined", pct(1)),
            ("Oracle mean quality", "bank", "sixty_splits/oracle/max_quality/mean", pct(1)),
            ("Oracle saving at the reference's quality", "bank",
             "sixty_splits/oracle/saving_at_reference_quality_pct/mean", pctv(1)),
        ]),
        ("Response bank, cold start (fit on the calibration tasks, score the rest)", [
            ("DeepSeek V4 Pro (reference) quality", "bank", "cold_start/single_models/deepseek-v4-pro/quality", pct(1)),
            ("Kimi K2.7 Code quality", "bank", "cold_start/single_models/kimi-k2.7-code/quality", pct(1)),
            ("Family router, highest quality", "bank", "cold_start/family/max_quality", pct(1)),
            ("Category router, highest quality", "bank", "cold_start/category/max_quality", pct(1)),
            ("Oracle, highest quality", "bank", "cold_start/oracle/max_quality", pct(1)),
            ("MMLU-Pro calibration tasks", "bank", "cold_start/family_router_at_price_0/by_family/mmlu_pro/"
             "calibration_tasks", integer),
            ("Models tied for best on them", "bank", "cold_start/family_router_at_price_0/by_family/mmlu_pro/"
             "tied_at_top_in_calibration", text),
            ("Model the router picks (the cheaper of the tie)", "bank", "cold_start/family_router_at_price_0/"
             "by_family/mmlu_pro/chosen_at_price_0", text),
            ("Its quality on the MMLU-Pro evaluation tasks", "bank", "cold_start/family_router_at_price_0/by_family/"
             "mmlu_pro/evaluation_quality/glm-5-3-flash", pct(1)),
            ("Best model on those tasks, and its quality", "bank", "cold_start/family_router_at_price_0/by_family/"
             "mmlu_pro/evaluation_quality/kimi-k2.7-code", lambda v: f"kimi-k2.7-code, {100 * v:.1f}%"),
        ]),
    ]),
    ("Key Insights", [
        ("The price is the slope of the optimal curve (task-type predictions, 3,000 queries)", [
            ("Price at budget 2%, normalized", "sensitivity", "differentiable_points[kind=task-mean,"
             "budget_fraction=0.02]/price_highs", fixed(2)),
            ("Price at budget 25%, normalized", "sensitivity", "differentiable_points[kind=task-mean,"
             "budget_fraction=0.25]/price_highs", fixed(2)),
            ("Oracle price at budget 10% (spending more buys nothing)", "sensitivity", "differentiable_points["
             "kind=oracle,budget_fraction=0.1]/price_highs", fixed(2)),
            ("Oracle: budget at which the price reaches 0", "sensitivity",
             "curves[kind=oracle]/budget_fraction_where_price_reaches_0", pct(1)),
            ("Task-type predictions: budget at which the price reaches 0", "sensitivity",
             "curves[kind=task-mean]/budget_fraction_where_price_reaches_0", pct(1)),
        ]),
        ("Optimizer's curse: planned minus delivered quality, RouterBench, mean of 5 seeds", [
            ("Task-type router, budget 5%", "optimizers_curse", f"{CURSE.format('task-mean', '0.05', 'base')}/gap/mean",
             pts(2)),
            ("Ridge text router, budget 5%", "optimizers_curse",
             f"{CURSE.format('ridge text+task', '0.05', 'base')}/gap/mean", pts(2)),
            ("Ridge text-only router, budget 5%", "optimizers_curse",
             f"{CURSE.format('ridge text', '0.05', 'base')}/gap/mean", pts(2)),
            ("Task-type router, budget 25%", "optimizers_curse",
             f"{CURSE.format('task-mean', '0.25', 'base')}/gap/mean", pts(2)),
            ("Ridge text router, budget 25%", "optimizers_curse",
             f"{CURSE.format('ridge text+task', '0.25', 'base')}/gap/mean", pts(2)),
            ("Ridge text router, budget 5%: delivered cost above budget", "optimizers_curse",
             f"{CURSE.format('ridge text+task', '0.05', 'base')}/overspend_pct/mean", pctv(2)),
            ("Ridge text-only router, budget 5%: delivered cost above budget", "optimizers_curse",
             f"{CURSE.format('ridge text', '0.05', 'base')}/overspend_pct/mean", pctv(2)),
            ("Lower confidence bound: change in delivered quality, ridge text router, budget 5%", "optimizers_curse",
             f"{CURSE.format('ridge text+task', '0.05', 'lcb')}/delivered_change/mean", pts(2)),
            ("Shrinkage: change in delivered quality, ridge text router, budget 5%", "optimizers_curse",
             f"{CURSE.format('ridge text+task', '0.05', 'shrink')}/delivered_change/mean", pts(2)),
            ("Shrinkage: change in delivered quality, ridge text router, budget 25%", "optimizers_curse",
             f"{CURSE.format('ridge text+task', '0.25', 'shrink')}/delivered_change/mean", pts(2)),
        ]),
        ("Optimizer's curse on the response bank, budget 50%", [
            ("60 splits, family router: planned minus delivered", "optimizers_curse",
             "bank/sixty_splits/family/0.5/gap/mean", pts(2)),
            ("60 splits, category router: planned minus delivered", "optimizers_curse",
             "bank/sixty_splits/category/0.5/gap/mean", pts(2)),
            ("Cold start, family router: planned", "optimizers_curse", "bank/cold_start/family/0.5/planned", pct(1)),
            ("Cold start, family router: delivered", "optimizers_curse", "bank/cold_start/family/0.5/delivered",
             pct(1)),
            ("Cold start, category router: planned", "optimizers_curse", "bank/cold_start/category/0.5/planned",
             pct(1)),
            ("Cold start, category router: delivered", "optimizers_curse", "bank/cold_start/category/0.5/delivered",
             pct(1)),
            ("Cold start, family router shrunk with strength 100 (grid only, no validation fold): delivered",
             "optimizers_curse",
             "bank/cold_start_fix_grid_at_50pct/family/shrink/100/delivered", pct(1)),
            ("Where that plan sends traffic", "optimizers_curse",
             ("bank/cold_start_fix_grid_at_50pct/family/shrink/100/shares", "bank/models"), shares),
        ]),
        ("Traffic caps (task-type predictions, 3,000 queries, caps 25% per model and 10% for GPT-4)", [
            ("LP with caps, rounded, minus tuned greedy, budget 5%", "caps", f"{CAP.format(0.05)}/"
             "lp_rounded_minus_greedy_q", pts(1)),
            ("Same, budget 10%", "caps", f"{CAP.format(0.1)}/lp_rounded_minus_greedy_q", pts(1)),
            ("Same, budget 25%", "caps", f"{CAP.format(0.25)}/lp_rounded_minus_greedy_q", pts(1)),
            ("LP beats greedy at every budget and predictor", "caps", "summary/lp_rounded_beats_greedy_everywhere",
             yes),
            ("Quality given up to the caps, budget 25%", "caps", f"{CAP.format(0.25)}/quality_cost_of_caps", size(1)),
            ("Cap price for Yi 34B, budget 5%", "caps", f"{CAP.format(0.05)}/cap_prices/Yi-34B-Chat", fixed(3)),
            ("Cap price for GPT-4, budget 10%", "caps", f"{CAP.format(0.1)}/cap_prices/gpt-4-1106-preview", fixed(3)),
            ("Cap price for GPT-4, budget 25%", "caps", f"{CAP.format(0.25)}/cap_prices/gpt-4-1106-preview", fixed(3)),
            ("Most split queries with caps (theory: 1 + binding caps)", "caps", "summary/max_split_queries", integer),
        ], "With task-type predictions the capped LP has many optimal plans with the same planned quality, so the "
           "delivered quality of the returned plan can move by a few hundredths of a point from one machine to "
           "another."),
        ("Small choices that move results", [
            ("Ridge text router at 25%, Step 2 setting (penalty 1)", "ridge_penalty_check",
             "results/ridge text+task/quality_at_25pct/step2_alpha1_sklearn_vocabulary", pct(1)),
            ("Same, penalty chosen on the validation fold", "ridge_penalty_check",
             "results/ridge text+task/quality_at_25pct/step5_alpha_chosen", pct(1)),
            ("Queries assigned differently at price 0 by the old tie epsilon", "numerics",
             "tie_epsilon/queries_assigned_differently_at_price_0", integer),
            ("Oracle cost at its highest quality, old epsilon", "numerics",
             "tie_epsilon/envelope_cost_at_max_quality_legacy", USD),
            ("Oracle cost at its highest quality, exact ties", "numerics",
             "tie_epsilon/envelope_cost_at_max_quality_exact", USD),
        ]),
    ]),
    ("Major Conclusions", [
        ("Headline numbers", [
            ("Task-type router at 25% of GPT-4's cost, mean of 5 seeds", RB,
             "seed_spread/task-mean/quality_at_25pct/mean", pct(1)),
            ("Its gain over the best mix of single models, mean of 5 seeds", RB,
             "seed_spread/task-mean/gain_over_single_mix_at_25pct/mean", pts(1)),
            ("Saving at GPT-4's quality, seed 608, with its bootstrap interval", "bootstrap_routerbench",
             "stats/task-mean/saving_at_reference_quality_pct",
             lambda v: f"{v['point']:.1f}% [{v['ci95_all_reps'][0]:.1f}%, {v['ci95_all_reps'][1]:.1f}%]"),
            ("Dual against HiGHS at 10,950 queries", "scaling", "rows[n=10950,budget_fraction=0.05]/"
             "highs_over_dual_exact", times),
            ("Optimizer's curse, cold start, category router", "optimizers_curse",
             "bank/cold_start/category/0.5/gap", pts(1)),
            ("Optimizer's curse, 60 splits, family router", "optimizers_curse", "bank/sixty_splits/family/0.5/gap/mean",
             pts(2)),
        ]),
    ]),
    ("Suggestions for Improvement", [
        ("Where the room is", [
            ("Oracle at 25% of GPT-4's cost, mean of 5 seeds", RB, "seed_spread/oracle/quality_at_25pct/mean",
             pct(1)),
            ("Task-type router at 25%, mean of 5 seeds", RB, "seed_spread/task-mean/quality_at_25pct/mean", pct(1)),
            ("Task-type router quality RMSE (predicting a 0 or 1 outcome per query)", "predictors",
             "seeds/608/task_mean/test_quality_rmse", fixed(3)),
            ("Cold start, category router: planned minus delivered", "optimizers_curse",
             "bank/cold_start/category/0.5/gap", pts(1)),
            ("Ridge text-only router, budget 25%: delivered cost above budget", "optimizers_curse",
             f"{CURSE.format('ridge text', '0.25', 'base')}/overspend_pct/mean", pctv(2)),
        ]),
    ]),
]
# The gate report's numbers table: a short pick of the rows above, rendered between its markers.
REPORT_ROWS = [
    ("Solver comparison instances (3 sizes, 4 budgets, true and task-type quality)", "solver_agreement",
     "summary/instances", integer),
    ("Bisection plus tie fill against HiGHS: largest objective difference", "solver_agreement",
     "summary/bisection/max_abs_objective_minus_highs", sci),
    ("Clarabel against HiGHS: largest objective difference", "solver_agreement",
     "summary/clarabel/max_abs_objective_minus_highs", sci),
    ("Subgradient, Polyak step, 400 iterations: largest gap to the optimum", "solver_agreement",
     "summary/subgradient_polyak/max_abs_objective_minus_highs", sci),
    ("Every LP solution passes the KKT check (tolerance 1e-6)", "solver_agreement",
     "summary/all_lp_solutions_pass_kkt", yes),
    ("Largest strong-duality gap, phi(lambda*) minus f*", "duality", "summary/max_abs_strong_gap", sci),
    ("Tiny instances solved by enumerating every whole plan", "brute_force", "summary/tiny_instances", integer),
    ("Violations found on them", "brute_force", "summary/violations", integer),
    ("Largest rounding loss, in queries (theory: below 1)", "brute_force", "summary/max_rounding_loss_queries",
     fixed(3)),
    ("Most split queries at an LP optimum, no caps (theory: 1)", "solver_agreement",
     "summary/max_split_queries_highs", integer),
    ("Shadow price against a finite difference of f*: largest relative error", "sensitivity",
     "summary/max_closest_rel_error_where_budget_binds", sci),
    ("Log barrier: gap to the HiGHS optimum at its last centre", IP, "summary/final_gap", sci),
    ("Log barrier: relative price difference from HiGHS", IP, "summary/barrier_price_rel_diff", sci),
    ("HiGHS time over dual time, 10,950 queries, budget 5%", "scaling",
     "rows[n=10950,budget_fraction=0.05]/highs_over_dual_exact", times),
    ("GPT-4 on held-out queries: mean quality", "reproduction",
     "routerbench_single_models/gpt-4-1106-preview/quality", pct(1)),
    ("GPT-4: mean cost per query", "reproduction", "routerbench_single_models/gpt-4-1106-preview/cost", USD),
    ("Task-type router at 25% of GPT-4's cost, mean of 5 seeds", RB, "seed_spread/task-mean/quality_at_25pct/mean",
     pct(1)),
    ("Same, standard deviation over the 5 seeds", RB, "seed_spread/task-mean/quality_at_25pct/std", size(2)),
    ("Its gain over the best mix of single models, mean of 5 seeds", RB,
     "seed_spread/task-mean/gain_over_single_mix_at_25pct/mean", pts(1)),
    ("Saving at GPT-4's quality, seed 608, with its bootstrap 95% interval", "bootstrap_routerbench",
     "stats/task-mean/saving_at_reference_quality_pct",
     lambda v: f"{v['point']:.1f}% [{v['ci95_all_reps'][0]:.1f}%, {v['ci95_all_reps'][1]:.1f}%]"),
    ("Saving at GPT-4's quality, lowest and highest of the 5 seeds", RB,
     "seed_spread/task-mean/saving_at_reference_quality_pct/values", lambda v: f"{min(v):.1f}% to {max(v):.1f}%"),
    ("Ridge text router: resamples where it never reaches GPT-4's quality", "bootstrap_routerbench",
     "stats/ridge text+task/saving_at_reference_quality_pct/share_missing", pct(1)),
    ("Oracle: saving at GPT-4's quality, seed 608", RB, "primary/oracle/saving_at_reference_quality_pct", pctv(1)),
    ("Response bank, family router at 50% of the reference's cost, mean of 60 splits", "bank",
     "sixty_splits/family/quality_at_50pct/mean", pct(1)),
    ("Its gain over the best mix of single models", "bank", "sixty_splits/family/gain_over_single_mix_at_50pct/mean",
     pts(1)),
    ("Splits where the family router reaches the reference's full quality", "bank",
     "sixty_splits/family/saving_at_reference_quality_pct/share_defined", pct(1)),
    ("Its saving there, median over those splits (below 0 means it costs more)", "bank",
     "sixty_splits/family/saving_at_reference_quality_pct/median", pctv(1)),
    ("Optimizer's curse, 60 splits, family router at 50%: planned minus delivered", "optimizers_curse",
     "bank/sixty_splits/family/0.5/gap/mean", pts(2)),
    ("Optimizer's curse, cold start, category router at 50%: planned", "optimizers_curse",
     "bank/cold_start/category/0.5/planned", pct(2)),
    ("Same: delivered", "optimizers_curse", "bank/cold_start/category/0.5/delivered", pct(2)),
    ("Traffic caps: LP minus tuned greedy, task-type predictions, budgets 5%, 10%, 25%", "caps",
     tuple(f"{CAP.format(f)}/lp_rounded_minus_greedy_q" for f in (0.05, 0.1, 0.25)), lambda v: ", ".join(
         pts(1)(x) for x in v)),
]

HEADER = """# Numbers for the EE 608 deck

Generated by `experiments/21_numbers.py` from the files in `results/`. Do not edit by hand. `make ee608`
rebuilds it, and a test fails if it falls out of date.

How to read it:

- Source names a file in `results/` (add `.json`) and the key inside it. Keys are paths separated by `/`.
  A part such as `rows[kind=task-mean,budget_fraction=0.05]` picks the list entry with those fields.
- Quality is a mean score between 0 and 1, shown as a percentage. A point is 0.01 of quality.
- Budgets are shares of the reference model's mean cost per query: GPT-4 on RouterBench, DeepSeek V4 Pro on
  the response bank.
- Prices come in two units. A normalized price is quality per unit of the reference model's mean cost. A raw
  price is quality per dollar of mean cost per query. They differ by that mean cost, so both appear where a
  price is quoted.
- RouterBench rows use split seed 608 unless they say 5 seeds (608 to 612). LP-only checks use a 3,000-query
  sample of the held-out set.
- "not defined" means the router never reaches that quality, so no saving exists.
"""


def table(rows, cache: dict[str, dict]) -> list[str]:
    lines = ["| Number | Value | Source |", "|---|---|---|"]
    for label, name, key, fmt in rows:
        data = cache.setdefault(name, results.read(name))
        keys = key if isinstance(key, tuple) else (key,)
        values = [results.resolve(data, k) for k in keys]
        value = values if isinstance(key, tuple) else values[0]
        shown = "not defined" if value is None else fmt(value)
        source = " ".join(f"`{k}`" for k in keys)
        lines.append(f"| {label} | {shown} | `{name}` {source} |")
    return lines


def render() -> str:
    cache: dict[str, dict] = {}
    lines = [HEADER]
    for section, tables in SECTIONS:
        lines.append(f"## {section}\n")
        for heading, rows, *note in tables:
            lines += [f"### {heading}\n", *table(rows, cache), ""]
            for n in note:
                lines += [n(lambda name: cache.setdefault(name, results.read(name))) if callable(n) else n, ""]
    return "\n".join(lines).rstrip() + "\n"


def step2_table() -> str:
    rows = results.read("reproduction")["rows"]
    out = ["| Quantity | Expected | Obtained | Difference | Tolerance | Within |", "|---|---|---|---|---|---|"]
    for r in rows:
        tol = r["tolerance"]
        tol_text = "exact" if r["tolerance_kind"] == "exact" else f"{tol:.3g}"
        out.append(f"| {r['quantity']} | {r['expected']:g} | {r['obtained']:.6g} | {r['difference']:.2g} | "
                   f"{tol_text} | {yes(r['within_tolerance'])} |")
    return "\n".join(out)


def fill(report: str, name: str, body: str) -> str:
    """Replace what sits between the report's <!-- name start --> and <!-- name end --> markers."""
    block = re.compile(rf"(<!-- {name} start -->).*?(<!-- {name} end -->)", re.S)
    return block.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", report)


def report_with_tables(report: str) -> str:
    report = fill(report, "step2 table", step2_table())
    return fill(report, "numbers table", "\n".join(table(REPORT_ROWS, {})))


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render())
    print(f"wrote {OUT.relative_to(ROOT)}")
    if REPORT.exists():
        REPORT.write_text(report_with_tables(REPORT.read_text()))
        print(f"updated the generated tables in {REPORT.relative_to(ROOT)}")
