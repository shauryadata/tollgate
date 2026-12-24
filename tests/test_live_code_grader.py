"""The coding grader without Docker: decoding the tests, the container's flags, and what happens to its output.

What the container itself allows is checked by experiments/live/sandbox_check.py, which needs Docker.
"""

import base64
import importlib.util
import json
import os
import pickle
import subprocess
import zlib
from pathlib import Path

import pytest

from tollgate.live import code_grader, testcases
from tollgate.live.code_grader import Answer, grade_many, grade_task, read_record, run_flags, to_grade
from tollgate.live.testcases import BadTestCases, decode_private, evaluation_sample
from tollgate.paths import ROOT

TESTS = [{"input": "1\n", "output": "2\n", "testtype": "stdin"}, {"input": "3\n", "output": "4\n", "testtype": "stdin"}]


def encoded(value) -> str:
    return base64.b64encode(zlib.compress(value if isinstance(value, bytes) else pickle.dumps(value))).decode()


# Decoding


def test_decodes_both_forms_the_dataset_uses():
    assert decode_private(encoded(json.dumps(TESTS))) == TESTS
    assert decode_private(json.dumps(TESTS)) == TESTS


class Payload:
    def __init__(self, marker):
        self.marker = marker

    def __reduce__(self):
        return os.system, (f"touch {self.marker}",)


def test_a_pickle_that_calls_os_system_is_refused_and_does_nothing(tmp_path):
    marker = tmp_path / "it-ran"
    for payload in (pickle.dumps(Payload(marker)), pickle.dumps(Payload(marker), protocol=0),
                    f"cposix\nsystem\n(S'touch {marker}'\ntR.".encode()):
        with pytest.raises(BadTestCases, match="refused to decode"):
            decode_private(encoded(payload))
    assert not marker.exists()
    pickle.loads(pickle.dumps(Payload(marker)))  # the payload is real: an ordinary load runs it
    assert marker.exists()


@pytest.mark.parametrize("payload", [
    pickle.dumps(len), pickle.dumps(ValueError("x")), pickle.dumps(slice(1)), b"cbuiltins\neval\n(S'1'\ntR."])
def test_no_import_is_allowed_not_even_a_harmless_one(payload):
    with pytest.raises(BadTestCases, match="refused to decode"):
        decode_private(encoded(payload))


@pytest.mark.parametrize("field", ["not base64!", encoded(b"not a pickle"), encoded({"a": 1}), encoded("[1, 2]"),
                                   base64.b64encode(b"not zlib").decode(), encoded(json.dumps([{"input": "1"}]))])
def test_anything_unexpected_is_refused(field):
    with pytest.raises((BadTestCases, json.JSONDecodeError)):
        decode_private(field)


def test_a_field_that_unpacks_without_end_is_refused(monkeypatch):
    monkeypatch.setattr(testcases, "MAX_DECODED_BYTES", 1000)
    with pytest.raises(BadTestCases, match="more than 1000 bytes"):
        decode_private(encoded("x" * 5000))


def test_the_sample_has_public_tests_first_and_the_function_name():
    record = {"public_test_cases": json.dumps(TESTS[:1]), "private_test_cases": encoded(json.dumps(TESTS[1:])),
              "metadata": json.dumps({"func_name": "solve"})}
    sample, count = evaluation_sample(record)
    assert count == 2
    assert json.loads(sample) == {"inputs": ["1\n", "3\n"], "outputs": ["2\n", "4\n"], "fn_name": "solve"}
    with pytest.raises(BadTestCases, match="without tests"):
        evaluation_sample({"public_test_cases": "[]", "private_test_cases": "[]", "metadata": "{}"})


# The container


def test_a_grading_run_has_every_restriction_and_can_write_one_file(tmp_path):
    flags = run_flags(tmp_path, "name")
    pairs = set(zip(flags, flags[1:], strict=False))
    for pair in (("--network", "none"), ("--cap-drop", "ALL"), ("--user", "10001:10001"), ("--pids-limit", "128"),
                 ("--memory", "4g"), ("--memory-swap", "4g"), ("--security-opt", "no-new-privileges"),
                 ("--mount", f"type=bind,source={tmp_path},target=/job,readonly"),
                 ("--mount", f"type=bind,source={tmp_path}/output.json,target=/job/output.json"),
                 ("--ulimit", "fsize=67108864"), ("--pull", "never")):
        assert pair in pairs
    assert "--read-only" in flags and "--rm" in flags and any(f.startswith("/tmp:") and "noexec" in f for f in flags)
    assert any(a == "--cpus" for a in flags)
    assert flags.count("--mount") == 2 and not {"-v", "--volume", "--privileged", "--env", "-e"} & set(flags)


def fake_container(kill=(), seen=None):
    def container(folder, limit):
        job = json.loads((folder / "input.json").read_text())
        if seen is not None:
            seen.append((folder, sorted(p.name for p in folder.iterdir()), limit, job))
        if any(a["answer_id"] in kill for a in job["answers"]):
            return
        graded = [{"answer_id": a["answer_id"], "passed": "right" in a["text"], "tests_run": 2, "code_chars": 5,
                   "error_code": None if "right" in a["text"] else -2, "error": "", "solution_seconds": 0.1}
                  for a in job["answers"]]
        (folder / "output.json").write_text(json.dumps({"seconds": 1.0, "graded": graded}))
    return container


def test_the_job_folder_holds_one_task_and_is_deleted():
    seen = []
    out = grade_task('{"inputs": []}', 2, [Answer("a", "right"), Answer("b", "no")], fake_container(seen=seen))
    assert [r["passed"] for r in out] == [True, False]
    folder, files, limit, job = seen[0]
    assert files == ["input.json", "output.json"] and not folder.exists()
    assert job["timeout_seconds"] == 6 and limit > 2 * 7


@pytest.mark.parametrize("ending", ["killed", "too slow", "normal"])
def test_an_output_counts_only_if_the_grader_ended_normally(monkeypatch, ending):
    def forge(*args, **options):
        if args[0] == "kill":
            return None
        folder = next(a for a in args if a.endswith("target=/job,readonly")).split("source=")[1].split(",")[0]
        fake_container()(Path(folder), 1)
        if ending == "too slow":
            raise subprocess.TimeoutExpired("docker", 1)
        return subprocess.CompletedProcess(args, 137 if ending == "killed" else 0)

    monkeypatch.setattr(code_grader, "docker", forge)
    result, = grade_task("{}", 1, [Answer("a", "right")])
    assert result["passed"] is (ending == "normal")


@pytest.mark.parametrize("text", [
    "", "not json", "[]", "{}", '{"seconds": 1, "graded": 5}', '{"seconds": 1, "graded": []}',
    '{"seconds": 1, "graded": [{"answer_id": "someone else", "passed": true}]}'])
def test_a_damaged_output_is_no_result(text):
    def container(folder, limit):
        (folder / "output.json").write_text(text)

    result, = grade_task("{}", 1, [Answer("a", "right")], container)
    assert not result["passed"] and to_grade(result).outcome == "grader_error"


def test_an_answer_that_kills_the_container_does_not_take_the_others_with_it():
    seen = []
    out = grade_task("{}", 1, [Answer("a", "right"), Answer("bomb", "x"), Answer("c", "right")],
                     fake_container({"bomb"}, seen))
    assert [(r["answer_id"], r["passed"]) for r in out] == [("a", True), ("bomb", False), ("c", True)]
    assert to_grade(out[1]).outcome == "grader_error" and len(seen) == 4


def test_big_tests_run_fewer_answers_at_a_time(monkeypatch):
    seen = []
    monkeypatch.setattr(code_grader, "BIG_SAMPLE_BYTES", 10)
    grade_task("x" * 20, 1, [Answer(str(i), "right") for i in range(5)], fake_container(seen=seen))
    assert seen[0][3]["processes"] == 2


def test_results_are_recorded_at_once_and_never_graded_twice(tmp_path):
    record, seen = tmp_path / "cells.jsonl", []
    jobs = [("t1", [Answer("a", "right"), Answer("b", "no")]), ("t2", [Answer("a", "right")])]
    options = {"sample_of": lambda task: ("{}", 1), "container": fake_container(seen=seen), "say": lambda line: None}
    first = grade_many(jobs, record, **options)
    assert {k: v["passed"] for k, v in first.items()} == {("t1", "a"): True, ("t1", "b"): False, ("t2", "a"): True}
    again = grade_many([*jobs, ("t2", [Answer("a", "right"), Answer("new", "no")])], record, **options)
    assert len(seen) == 3 and [a["answer_id"] for a in seen[2][3]["answers"]] == ["new"] and len(again) == 4


def test_a_time_out_gets_one_second_try_and_both_results_stay_on_record(tmp_path):
    spec = importlib.util.spec_from_file_location("again", ROOT / "experiments" / "live" / "time_limit_again.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    record, seen = tmp_path / "cells.jsonl", []
    first = [{"task_id": t, "answer_id": a, "passed": code == 0, "error_code": code, "code_chars": 5}
             for t, a, code in (("t1", "slow", -3), ("t1", "wrong", -2), ("t2", "too slow", -3), ("t2", "right", 0))]
    record.write_text("".join(json.dumps(r) + "\n" for r in first))
    text = {("t1", "slow"): "right", ("t2", "too slow"): "no"}
    for _ in range(2):  # a second call grades nothing and adds nothing
        rows = [json.loads(line) for line in record.read_text().splitlines()]
        assert script.stopped_by_the_limit(rows) == list(text)
        done = script.repeat(record, list(text), text, sample_of=lambda task: ("{}", 1),
                             container=fake_container(seen=seen), say=lambda line: None)
        assert {k: r["passed"] for k, r in done.items()} == {("t1", "slow"): True, ("t2", "too slow"): False}
        rows = [json.loads(line) for line in record.read_text().splitlines()]
        assert rows[:4] == first and [r["again"] for r in rows[4:]] == [True, True] and len(seen) == 2
    assert {k: r["passed"] for k, r in read_record(record).items()} == {
        ("t1", "slow"): True, ("t1", "wrong"): False, ("t2", "too slow"): False, ("t2", "right"): True}


def test_a_killed_run_leaves_no_decoded_tests_behind(tmp_path, monkeypatch):
    monkeypatch.setattr(code_grader.tempfile, "gettempdir", lambda: str(tmp_path))
    dead, alive = tmp_path / "tollgate-job-999999-abc", tmp_path / f"tollgate-job-{os.getpid()}-abc"
    other = tmp_path / "tollgate-job-notes"
    for folder in (dead, alive, other):
        folder.mkdir()
        (folder / "input.json").write_text("{}")
    code_grader.remove_leftovers()
    assert not dead.exists() and alive.exists() and other.exists()


@pytest.mark.parametrize("result, outcome, quality, parse_ok", [
    ({"passed": True, "code_chars": 9, "error_code": None}, "correct", 1, True),
    ({"passed": False, "code_chars": 9, "error_code": -2}, "wrong", 0, True),
    ({"passed": False, "code_chars": 9, "error_code": -3}, "time_limit", 0, True),
    ({"passed": False, "code_chars": 9, "error_code": -4}, "runtime_error", 0, True),
    ({"passed": False, "code_chars": 9, "error_code": -5}, "grader_error", 0, True),
    ({"passed": False, "code_chars": 0, "error_code": -4}, "unparsed", 0, False),
])
def test_outcomes(result, outcome, quality, parse_ok):
    grade = to_grade(result)
    assert (grade.outcome, grade.quality, grade.parse_ok, grade.parsed_answer) == (outcome, quality, parse_ok, None)
