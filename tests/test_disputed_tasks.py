"""The checks that tell a wrong benchmark task from a wrong answer. The inputs here are made up."""

import importlib.util
import json

import pytest

from tollgate.live.config import LIVE_RESULTS
from tollgate.live.report import load_tables
from tollgate.paths import ROOT

spec = importlib.util.spec_from_file_location("disputed_tasks", ROOT / "experiments" / "live" / "disputed_tasks.py")
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


def test_only_numbers_with_a_known_unit_count_as_options():
    question = "Options:\nA. 9.5 x 10^-27 J T-1\nB. 10,000 nm\nC. 10:00 PM\nD. 100 Pm\nE. 1 cm\nAnswer:"
    assert d.quantities(question) == pytest.approx({"A": 9.5e-27, "B": 1e-5, "E": 0.01})


def test_a_test_with_another_shape_is_found_and_empty_lists_are_fine():
    inputs = ["[[1, 2]]\n3", "[[3, 4], [5, 6]]\n1", "[0, 0]\n2", "[]\n2", "[[]]\n0", "[[1, 2]]", '[[1, 2]]\n"3"']
    assert d.odd_tests({"inputs": inputs}) == [3, 6, 7]
    assert d.odd_tests({"inputs": ['["a", 1]', '[1]', '["b"]', '["a", 1]']}) == []


def test_statements_that_accept_any_answer():
    assert d.SEVERAL.search("If there are multiple such orders, you may print any of them.")
    assert d.SEVERAL.search("If multiple pairs exist, any one of them is accepted.")
    assert not d.SEVERAL.search("It is guaranteed that there is exactly one such N.")
    assert not d.SEVERAL.search("There are multiple test cases. Print any of them.")  # two separate sentences


def test_reading_order():
    books = "5\n2 2 3\n1 4\n0\n0\n0\n"  # 1 needs 2 and 3, 2 needs 4, nobody needs 5
    good, bad = ["4 2 3", "3 4 2", "4 3 2"], ["2 4 3", "4 2", "4 2 3 3", "4 2 3 5"]
    assert [d.valid_reading_order(books, line, 0) for line in good + bad] == [True] * 3 + [False] * 4


def test_confused_villagers():
    contradiction = "2 2\n1 2 1\n2 1 0"  # they agree with each other only if exactly one of the two is confused
    assert [d.valid_confused_set(contradiction, x, 0) for x in ("10", "01", "00", "11", "-1", "1")] == [
        True, True, False, False, False, False]
    # Three honest-looking claims around a ring that no choice of liars explains unless someone is confused.
    ring = "3 3\n1 2 1\n2 3 1\n3 1 1"
    assert not d.valid_confused_set(ring, "000", 0) and d.valid_confused_set(ring, "100", 0)


def test_smallest_exponent():
    cases = "2\n3\n4"
    assert d.valid_power(cases, "2 7", 0) and d.valid_power(cases, "4 9", 0) and d.valid_power(cases, "2 5", 1)
    assert not d.valid_power(cases, "6 7", 0)  # already 1 at exponent 2
    assert not d.valid_power(cases, "2 5", 0)


def test_the_committed_findings_match_the_scores():
    file = LIVE_RESULTS / "disputed_tasks.json"
    if not file.exists():
        pytest.skip("results/live/disputed_tasks.json not built yet")
    found = json.loads(file.read_text())
    again = d.passed_by_no_model(load_tables())
    assert json.loads(json.dumps(again)) == found["passed_by_no_model"]
    for key in found["answer_keys"]:
        assert key["letter_by_formula"] != key["letter_in_key"] and abs(key["option_over_formula"] - 1) < 0.001
        assert "opus-xhigh" in key["arms_that_chose_the_formula"]
