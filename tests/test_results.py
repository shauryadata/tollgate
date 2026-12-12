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
