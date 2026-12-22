"""Grade every finished live answer once, with the graders that were frozen before any of them existed."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from tollgate.live import tables
from tollgate.live.code_grader import CODE_GRADER, CODE_VERSION, Answer, grade_many, run_container, to_grade
from tollgate.live.config import FAMILIES, Config
from tollgate.live.grading import MCQ_GRADER, MCQ_VERSION, Grade, grade_choice, unfinished_outcome
from tollgate.live.store import Store

GRADERS = {"mmlu_pro": (MCQ_GRADER, MCQ_VERSION), "livecodebench": (CODE_GRADER, CODE_VERSION)}


def final_answers(config: Config, requests: pd.DataFrame, responses: pd.DataFrame,
                  families: tuple[str, ...] = FAMILIES) -> pd.DataFrame:
    """The last attempt of every wanted answer, once it has succeeded or used all its attempts.

    A judge's verdict is not an answer to a task, so it is left out unless it is asked for.
    """
    wanted = requests[requests["family"].isin(families)]
    ended = wanted.merge(responses, on="request_id", validate="one_to_one").sort_values("attempt")
    ended["attempts"] = ended.groupby("custom_id")["attempt"].transform("max")
    last = ended.groupby("custom_id").tail(1)
    return last[(last["status"] == "succeeded") | (last["attempt"] >= config.batch["max_attempts"])]


def answer_texts(store: Store, finals: pd.DataFrame) -> dict[str, str]:
    """The visible text of each succeeded answer, read from the raw files."""
    texts = {}
    for (gate, chunk), rows in finals[finals["status"] == "succeeded"].groupby(["gate", "chunk_id"]):
        wanted = dict(zip(rows["custom_id"], rows["request_id"], strict=True))
        for line in Store(gate, store.root).results(chunk):
            if line["custom_id"] in wanted:
                texts[wanted[line["custom_id"]]] = tables.answer_text(line["result"]["message"])
    return texts


def grade_all(config: Config, store: Store, evaluations: dict[str, dict], *, workers: int = 1,
              container: Callable = run_container, sample_of: Callable | None = None,
              say: Callable[[str], None] = print) -> pd.DataFrame:
    """Grade what has no grade yet and rewrite the grades table. Earlier grades are kept as they are."""
    built = tables.build(config, store)
    finals = final_answers(config, built["requests"], built["responses"])
    texts = answer_texts(store, finals)
    old = {r["request_id"]: r for r in tables.read_rows(store, "grades")
           if (r["grader"], r["grader_version"]) in GRADERS.values()}
    new: dict[str, Grade] = {}
    code = defaultdict(list)
    for row in finals.itertuples():
        if row.request_id in old:
            continue
        text = texts.get(row.request_id)
        if row.status != "succeeded":
            new[row.request_id] = Grade(0, False, None, "failed")
        elif row.family == "mmlu_pro":
            task = evaluations[row.task_id]
            new[row.request_id] = grade_choice(text, row.stop_reason, task["answer"], task["labels"])
        elif outcome := unfinished_outcome(row.stop_reason):
            new[row.request_id] = Grade(0, False, None, outcome)
        else:
            code[row.task_id].append(Answer(row.request_id, text))
    if code:
        options = {"sample_of": sample_of} if sample_of else {}
        graded = grade_many(code.items(), record_file(store), workers, container=container, say=say, **options)
        new |= {a.answer_id: to_grade(graded[task, a.answer_id]) for task, answers in code.items() for a in answers}
    family = dict(zip(finals["request_id"], finals["family"], strict=True))
    now = datetime.now(UTC)
    rows = list(old.values())
    for request, g in new.items():
        grader, version = GRADERS[family[request]]
        rows.append({"request_id": request, "grader": grader, "grader_version": version, "quality": g.quality,
                     "parse_ok": g.parse_ok, "parsed_answer": g.parsed_answer, "outcome": g.outcome, "graded_at": now})
    say(f"{len(new)} answers graded now, {len(old)} already had a grade")
    return tables.write(store, "grades", rows)


def record_file(store: Store) -> Path:
    return store.root / f"code_grades_{CODE_VERSION}.jsonl"


def load_evaluations(tasks: pd.DataFrame) -> dict[str, dict]:
    return {t: json.loads(e) for t, e in zip(tasks["task_id"], tasks["evaluation"], strict=True)}
