"""Run a coding task's public tests on an answer's code. A signal for Gate 2C's escalation router, never a grade.

A coding task shows a few example tests in its prompt. Whoever holds an answer can run them without knowing the
hidden tests, so their outcome is something a router may look at before it decides to pay a stronger arm. The code
runs in the grading container, with every one of its limits and the same 6 seconds per test. The hidden tests are in
the same file. They stay encoded and never reach the container.

The grader stops at the first test that fails. So what is known of an answer is whether all public tests passed, how
many passed before the first failure, and whether that failure was the time limit.

One evaluation task shows no public test. There is nothing to run for it, so its answers are not run and get the
zeros of an answer that was not run. That was found when the evaluation answers were first run, and decided before
any outcome was read.
"""

from __future__ import annotations

import gzip
import json
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.live import tables
from tollgate.live.bank import load_manifest, tests_file
from tollgate.live.code_grader import CODE_VERSION, Answer, grade_many, read_record, run_container
from tollgate.live.config import Config
from tollgate.live.evaluation import RUNS, WORDING
from tollgate.live.grade import answer_texts, final_answers
from tollgate.live.grading import unfinished_outcome
from tollgate.live.store import Store
from tollgate.live.testcases import BadTestCases, public_sample

COLUMNS = ["task_id", "arm", "run", "sample_index", "public_tests", "ran", "all_passed", "tests_passed",
           "share_passed", "timed_out"]
STOPPED_BY_A_TEST = (-2, -3, -4)  # wrong answer, time limit, runtime error: the tests before it passed
TIME_LIMIT = -3


def record_file(store: Store) -> Path:
    return store.root / f"public_tests_{CODE_VERSION}.jsonl"


def load_public_sample(task_id: str) -> tuple[str, int]:
    return public_sample(json.loads(gzip.decompress(tests_file(task_id).read_bytes())))


def wanted(config: Config, store: Store, arms: tuple[str, ...], split: str) -> pd.DataFrame:
    """The coding answers of these arms that the analysis reads, on the tasks of one split."""
    built = tables.build(config, store)
    finals = final_answers(config, built["requests"], built["responses"])
    mine = finals[(finals["family"] == "livecodebench") & finals["arm"].isin(arms) & finals["run"].isin(RUNS)
                  & (finals["prompt"] == WORDING["livecodebench"]) & (finals["status"] == "succeeded")]
    return mine.merge(load_manifest()[["task_id", "split"]], on="task_id", validate="many_to_one").query(
        "split == @split").reset_index(drop=True)


def without_tests(tasks, sample_of: Callable = load_public_sample) -> set[str]:
    """The tasks among these that show no public test."""
    out = set()
    for task in tasks:
        try:
            sample_of(task)
        except BadTestCases:
            out.add(task)
    return out


def outcome(result: dict | None) -> dict:
    """What one run of the public tests says. None is an answer that was not run: cut off, refused, or without code."""
    if result is None or not result["code_chars"]:
        return {"ran": False, "all_passed": False, "tests_passed": 0, "share_passed": 0.0, "timed_out": False,
                "public_tests": result["tests"] if result else None}
    n = result["tests"]
    passed = n if result["passed"] else max(result["tests_run"] - 1, 0) if result[
        "error_code"] in STOPPED_BY_A_TEST else 0
    return {"ran": True, "all_passed": bool(result["passed"]), "tests_passed": int(passed),
            "share_passed": passed / n, "timed_out": result["error_code"] == TIME_LIMIT, "public_tests": n}


def run(config: Config, store: Store, arms: tuple[str, ...], split: str, *, container: Callable = run_container,
        sample_of: Callable = load_public_sample, say: Callable[[str], None] = print) -> pd.DataFrame:
    """Run the public tests on every wanted answer that ended normally, one container at a time."""
    answers = wanted(config, store, arms, split)
    finished = answers[answers["stop_reason"].map(unfinished_outcome).isna()]
    texts, jobs = answer_texts(store, finished), defaultdict(list)
    for row in finished.itertuples():
        jobs[row.task_id].append(Answer(row.request_id, texts[row.request_id]))
    none = without_tests(jobs, sample_of)
    done = grade_many([(task, mine) for task, mine in jobs.items() if task not in none], record_file(store),
                      workers=1, sample_of=sample_of, container=container, say=say)
    return table(answers, done, none)


def table(answers: pd.DataFrame, done: dict[tuple[str, str], dict], none: set[str] = frozenset()) -> pd.DataFrame:
    """One row per answer. `none` are the tasks that show no public test: their answers are not run."""
    rows = [{"task_id": a.task_id, "arm": a.arm, "run": a.run, "sample_index": a.sample_index,
             **outcome(done.get((a.task_id, a.request_id))), **({"public_tests": 0} if a.task_id in none else {})}
            for a in answers.itertuples()]
    out = pd.DataFrame(rows, columns=COLUMNS).sort_values(["arm", "run", "sample_index", "task_id"])
    return out.astype({"public_tests": "Int64"}).reset_index(drop=True)


def from_record(config: Config, store: Store, arms: tuple[str, ...], splits: tuple[str, ...]) -> pd.DataFrame:
    """The table of what has been run so far, without running anything."""
    done = read_record(record_file(store))
    answers = pd.concat([wanted(config, store, arms, s) for s in splits], ignore_index=True)
    finished = answers["stop_reason"].map(unfinished_outcome).isna()
    have = np.array([(t, r) in done for t, r in zip(answers["task_id"], answers["request_id"], strict=True)], bool)
    none = without_tests(sorted(set(answers["task_id"][finished.to_numpy() & ~have])))
    return table(answers[~finished.to_numpy() | have | answers["task_id"].isin(none).to_numpy()], done, none)
