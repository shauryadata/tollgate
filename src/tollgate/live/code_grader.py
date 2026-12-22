"""Grade model-written code with LiveCodeBench's own evaluator, inside a locked-down container.

Two things here are untrusted: the code the models wrote, and the third-party grading repo. Neither ever runs
on this machine directly. One container grades every answer to one task. Its job folder is the only thing it
can see, the output file is the only thing it can write, and the folder is deleted once the task is graded.
"""

from __future__ import annotations

import gzip
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import uuid
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from tollgate.live.bank import tests_file
from tollgate.live.docker import docker
from tollgate.live.grading import Grade
from tollgate.live.ledger import append_line
from tollgate.live.testcases import evaluation_sample
from tollgate.paths import ROOT

LCB_COMMIT = "28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24"
# -2 added sortedcontainers to the image. -3 made the job folder read-only, except for the output file.
CODE_GRADER, CODE_VERSION = "livecodebench", f"{LCB_COMMIT[:7]}-3"
IMAGE = f"tollgate-code-grader:{CODE_VERSION}"
IMAGE_SOURCE = ROOT / "infra" / "code-grader"
TIMEOUT_SECONDS = 6  # per test, as in the bank. Never changed to chase agreement.
MEMORY_GB = 4
PROCESSES = 5
BIG_SAMPLE_BYTES = 50_000_000  # every process holds its own copy of the tests, so big ones run fewer at a time
OUTCOMES = {-2: "wrong", -3: "time_limit", -4: "runtime_error"}
JOB_PREFIX = "tollgate-job-"
INPUT, OUTPUT = "input.json", "output.json"


@dataclass(frozen=True)
class Answer:
    answer_id: str
    text: str


def run_flags(folder: Path, name: str) -> list[str]:
    """Everything a grading container is denied. The walkthrough explains each flag."""
    return [
        "run", "--rm", "--name", name, "--pull", "never", "--init",
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=128m",
        "--memory", f"{MEMORY_GB}g", "--memory-swap", f"{MEMORY_GB}g",
        "--cpus", str(PROCESSES + 1),
        "--pids-limit", "128",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", "10001:10001",
        "--ulimit", "core=0", "--ulimit", "fsize=67108864",
        "--log-driver", "none",
        "--mount", f"type=bind,source={folder},target=/job,readonly",
        # The one file on this machine that the container may write. The file size limit above is its limit too.
        "--mount", f"type=bind,source={folder / OUTPUT},target=/job/{OUTPUT}",
        IMAGE,
    ]


@contextmanager
def job_folder(job: dict) -> Iterator[Path]:
    """The folder of one grading job. It is deleted afterwards, because it holds decoded tests."""
    with tempfile.TemporaryDirectory(prefix=f"{JOB_PREFIX}{os.getpid()}-") as name:
        folder = Path(name)
        folder.chmod(0o755)  # the container's user is not this one. The folder's parent is private to this user.
        (folder / INPUT).write_text(json.dumps(job))
        (folder / OUTPUT).touch()
        (folder / OUTPUT).chmod(0o666)
        yield folder


def run_container(folder: Path, limit_seconds: float) -> None:
    """Run one job. Its output counts only if the grader itself came to a normal end.

    Otherwise code could write an output that says it passed, and then stop the grader.
    """
    name = f"tollgate-grade-{uuid.uuid4().hex[:12]}"
    try:
        ended_well = docker(*run_flags(folder, name), timeout=limit_seconds, check=False).returncode == 0
    except subprocess.TimeoutExpired:
        docker("kill", name, check=False, timeout=60)
        ended_well = False
    if not ended_well:
        (folder / OUTPUT).write_text("")


def read_output(file: Path, answers: list[Answer]) -> list[dict] | None:
    """The grader's output, or None if it is empty, damaged, or about other answers."""
    try:
        result = json.loads(file.read_text())
        graded = [{**g, "container_seconds": result["seconds"]} for g in result["graded"]]
        return graded if [g["answer_id"] for g in graded] == [a.answer_id for a in answers] else None
    except (ValueError, KeyError, TypeError):
        return None


def grade_task(sample: str, tests: int, answers: list[Answer],
               container: Callable[[Path, float], None] = run_container, seconds: int = TIMEOUT_SECONDS) -> list[dict]:
    """Grade every answer to one task. An answer that takes the whole container down is graded alone.

    `seconds` is the limit per test. Only the parity check's diagnostic ever passes another value.
    """
    processes = min(len(answers), PROCESSES if len(sample) < BIG_SAMPLE_BYTES else 2)
    rounds = math.ceil(len(answers) / processes)
    # The evaluator's own global limit per answer, plus time to start and to read the tests.
    limit = rounds * ((seconds + 1) * tests + 5) + 20 + len(sample) / 1e6
    job = {"input_output": sample, "timeout_seconds": seconds, "processes": processes,
           "answers": [{"answer_id": a.answer_id, "text": a.text} for a in answers]}
    with job_folder(job) as folder:
        container(folder, limit)
        graded = read_output(folder / OUTPUT, answers)
    if graded is not None:
        return [{**g, "tests": tests} for g in graded]
    if len(answers) > 1:
        return [g for a in answers for g in grade_task(sample, tests, [a], container, seconds)]
    return [{"answer_id": answers[0].answer_id, "passed": False, "tests_run": 0, "code_chars": None,
             "error_code": None, "error": "the container gave no result", "solution_seconds": None, "tests": tests,
             "container_seconds": None}]


def remove_leftovers() -> None:
    """A run that was killed leaves its job folder behind, with decoded tests in it. The next run removes it."""
    for folder in Path(tempfile.gettempdir()).glob(f"{JOB_PREFIX}*"):
        owner = folder.name.removeprefix(JOB_PREFIX).split("-")[0]
        try:
            os.kill(int(owner), 0)
        except ProcessLookupError:
            shutil.rmtree(folder, ignore_errors=True)
        except (ValueError, PermissionError):
            continue


def load_sample(task_id: str) -> tuple[str, int]:
    return evaluation_sample(json.loads(gzip.decompress(tests_file(task_id).read_bytes())))


def grade_many(jobs: Iterable[tuple[str, list[Answer]]], record: Path, workers: int = 2,
               sample_of: Callable[[str], tuple[str, int]] = load_sample,
               container: Callable[[Path, float], None] = run_container, seconds: int = TIMEOUT_SECONDS,
               say: Callable[[str], None] = print) -> dict[tuple[str, str], dict]:
    """Grade many tasks. Each result is appended to `record` at once, and answers already there are skipped."""
    remove_leftovers()
    done = read_record(record)
    todo = [(task, [a for a in answers if (task, a.answer_id) not in done]) for task, answers in jobs]
    todo = [(task, answers) for task, answers in todo if answers]
    decoding, writing = threading.Lock(), threading.Lock()

    def one(task: str, answers: list[Answer]) -> list[dict]:
        with decoding:  # one large test file in memory at a time
            sample, tests = sample_of(task)
        graded = [{"task_id": task, **g} for g in grade_task(sample, tests, answers, container, seconds)]
        with writing:
            for g in graded:
                append_line(record, json.dumps(g))
        return graded

    with ThreadPoolExecutor(workers) as pool:
        futures = [pool.submit(one, task, answers) for task, answers in todo]
        for i, future in enumerate(as_completed(futures), 1):
            done |= {(g["task_id"], g["answer_id"]): g for g in future.result()}
            if i % 20 == 0 or i == len(futures):
                say(f"  graded {i} of {len(futures)} tasks")
    return done


def read_record(record: Path) -> dict[tuple[str, str], dict]:
    rows = [json.loads(line) for line in record.read_text().splitlines() if line] if record.exists() else []
    return {(r["task_id"], r["answer_id"]): r for r in rows}


def to_grade(result: dict) -> Grade:
    found = bool(result["code_chars"])
    if result["passed"]:
        return Grade(1, found, None, "correct")
    if result["code_chars"] == 0:
        return Grade(0, False, None, "unparsed")
    return Grade(0, found, None, OUTCOMES.get(result["error_code"], "grader_error"))


def build_image() -> str:
    """Build the image and return its size. The only step that uses the network."""
    done = docker("build", "--tag", IMAGE, str(IMAGE_SOURCE), check=False)
    if done.returncode:
        raise RuntimeError(done.stderr[-3000:])
    return docker("image", "inspect", IMAGE, "--format", "{{.Size}}").stdout.strip()
