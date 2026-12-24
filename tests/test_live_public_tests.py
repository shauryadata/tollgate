"""The public tests as a signal: only they reach the container, and what one run of them says. Nothing is run here."""

import json

import pandas as pd
import pytest

from tollgate.live import public_tests as P
from tollgate.live.testcases import BadTestCases, public_sample

TESTS = [{"input": "1\n", "output": "2\n", "testtype": "stdin"}, {"input": "3\n", "output": "4\n", "testtype": "stdin"}]


def test_the_public_sample_never_touches_the_hidden_tests():
    record = {"public_test_cases": json.dumps(TESTS), "private_test_cases": "not even valid base64 \x00",
              "metadata": json.dumps({"func_name": "solve"})}
    sample, count = public_sample(record)
    assert count == 2
    assert json.loads(sample) == {"inputs": ["1\n", "3\n"], "outputs": ["2\n", "4\n"], "fn_name": "solve"}
    with pytest.raises(BadTestCases, match="no public test"):
        public_sample({**record, "public_test_cases": "[]"})


def result(passed, tests_run, error_code, tests=3, code_chars=40):
    return {"passed": passed, "tests_run": tests_run, "error_code": error_code, "tests": tests,
            "code_chars": code_chars}


@pytest.mark.parametrize(("found", "want"), [
    (result(True, 3, None), (True, True, 3, 1.0, False)),
    (result(False, 2, -2), (True, False, 1, 1 / 3, False)),  # the grader stops at the first test that fails
    (result(False, 3, -3), (True, False, 2, 2 / 3, True)),
    (result(False, 1, -4), (True, False, 0, 0.0, False)),
    (result(False, 0, -1), (True, False, 0, 0.0, False)),  # code that does not compile passes nothing
    (result(False, 0, None, code_chars=0), (False, False, 0, 0.0, False)),  # an answer without code is not run
    (None, (False, False, 0, 0.0, False)),  # a cut-off or refused answer is not run
])
def test_what_one_run_says(found, want):
    got = P.outcome(found)
    assert (got["ran"], got["all_passed"], got["tests_passed"], got["share_passed"], got["timed_out"]) == (
        want[0], want[1], want[2], pytest.approx(want[3]), want[4])


def test_the_table_has_a_row_for_every_answer_and_no_grade():
    answers = pd.DataFrame({"task_id": ["c:2", "c:1", "c:1"], "arm": ["haiku-med", "haiku-med", "haiku-high"],
                            "run": ["c1", "c1", "c1"], "sample_index": 0, "request_id": ["r2", "r1", "r3"]})
    done = {("c:1", "r1"): result(True, 3, None), ("c:1", "r3"): result(False, 2, -2)}
    table = P.table(answers, done)
    assert list(table.columns) == P.COLUMNS and "quality" not in table.columns
    assert table[["arm", "task_id"]].to_numpy().tolist() == [["haiku-high", "c:1"], ["haiku-med", "c:1"],
                                                            ["haiku-med", "c:2"]]
    assert table["ran"].tolist() == [True, True, False] and table["all_passed"].tolist() == [False, True, False]
    assert table["public_tests"].isna().tolist() == [False, False, True]


def test_a_task_that_shows_no_public_test_is_not_run():
    def sample_of(task):
        if task == "c:2":
            raise BadTestCases("the task shows no public test")
        return "{}", 3

    assert P.without_tests(["c:1", "c:2"], sample_of) == {"c:2"}
    answers = pd.DataFrame({"task_id": ["c:1", "c:2"], "arm": "haiku-med", "run": "c1", "sample_index": 0,
                            "request_id": ["r1", "r2"]})
    table = P.table(answers, {("c:1", "r1"): result(True, 3, None)}, {"c:2"}).set_index("task_id")
    assert table.loc["c:2", ["ran", "all_passed", "tests_passed", "share_passed", "timed_out"]].tolist() == [
        False, False, 0, 0.0, False]
    assert table["public_tests"].tolist() == [3, 0]
