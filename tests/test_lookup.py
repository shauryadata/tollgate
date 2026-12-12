"""The key paths that NUMBERS.md uses to cite a value in a results file."""

import pytest

from tollgate.results import resolve

DOC = {
    "rows": [
        {"kind": "oracle", "budget_fraction": 0.1, "price": 0.0},
        {"kind": "task-mean", "budget_fraction": 0.1, "price": 0.5},
        {"kind": "task-mean", "budget_fraction": 0.25, "price": 0.17},
    ],
    "summary": {"a/b": 1, "x": {"y": [10, 20]}},
    "steps": [{"step": "diminishing a=R/G", "n": 726}],
}


def test_plain_path_and_index():
    assert resolve(DOC, "summary/x/y/1") == 20


def test_selector_picks_one_entry():
    assert resolve(DOC, "rows[kind=task-mean,budget_fraction=0.25]/price") == 0.17


def test_selector_compares_numbers_with_tolerance():
    assert resolve(DOC, "rows[kind=task-mean,budget_fraction=0.10000000000001]/price") == 0.5


def test_selector_value_may_contain_a_slash():
    assert resolve(DOC, "steps[step=diminishing a=R/G]/n") == 726


def test_selector_must_be_unique():
    with pytest.raises(KeyError):
        resolve(DOC, "rows[kind=task-mean]/price")
    with pytest.raises(KeyError):
        resolve(DOC, "rows[kind=nobody]/price")


def test_wildcard_and_escaped_slash():
    assert resolve(DOC, "rows/*/price") == [0.0, 0.5, 0.17]
    assert resolve(DOC, "summary/a~1b") == 1
