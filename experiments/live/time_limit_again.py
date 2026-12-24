"""Grade the answers that the time limit stopped once more, on a quiet machine.

The Mac ran short of memory while containers were grading, on Dec 22 with the bank's answers and on Dec 23 with
Claude's. A machine that swaps can turn a pass into a time-out, and never a time-out into a pass. So every answer that
was stopped by the limit since Gate 2A is graded again with the same grader and the same 6 seconds, one container at a
time. The rule is the same for the bank and for every arm. The new result is appended to the record, where the last one
counts. The first one stays in the file. Writes results/live/time_limit_again.json.

    python experiments/live/time_limit_again.py        Gate 2B: the bank's answers and Claude's
    python experiments/live/time_limit_again.py 2C     the answers of Gate 2C, by the same rule, into
                                                       results/live/time_limit_again_2c.json
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from tollgate.live import tables
from tollgate.live.bank import load_bank
from tollgate.live.code_grader import CODE_VERSION, TIMEOUT_SECONDS, Answer, grade_many, read_record, to_grade
from tollgate.live.config import load_config
from tollgate.live.grade import answer_texts, final_answers, grade_all, load_evaluations, record_file
from tollgate.live.ledger import append_line
from tollgate.live.parity import FOLDER, bank_scores
from tollgate.live.store import Store
from tollgate.results import Run

GATE_2A_ANSWERS = 1940  # of the bank, at the start of its record
TIME_LIMIT = -3


def stopped_by_the_limit(rows: list[dict]) -> list[tuple[str, str]]:
    """The answers whose first result was a time-out."""
    return [(r["task_id"], r["answer_id"]) for r in rows if r["error_code"] == TIME_LIMIT and not r.get("again")]


def repeat(record: Path, stopped: list[tuple[str, str]], text: dict[tuple[str, str], str], **options) -> dict:
    """Grade these answers again and add the results to their record. A second call adds nothing."""
    second, jobs = record.with_name(f"{record.stem}_again.jsonl"), defaultdict(list)
    for task, answer in stopped:
        jobs[task].append(Answer(answer, text[task, answer]))
    grade_many(jobs.items(), second, workers=1, **options)
    done = read_record(second)
    have = {(r["task_id"], r["answer_id"]) for r in map(json.loads, record.read_text().splitlines()) if r.get("again")}
    for key in stopped:
        if key not in have:
            append_line(record, json.dumps({**done[key], "again": True}))
    return {key: done[key] for key in stopped}


def summary(rows: list[dict]) -> dict:
    return {"answers": len(rows), "passed_the_second_time": sum(r["passed_the_second_time"] for r in rows),
            "rows": rows}


def of_the_bank() -> dict:
    record = FOLDER / f"code_cells_{CODE_VERSION}.jsonl"
    stopped = stopped_by_the_limit([json.loads(x) for x in record.read_text().splitlines()][GATE_2A_ANSWERS:])
    done = repeat(record, stopped, {(r.task_id, r.model_id): r.text or "" for r in load_bank("responses").itertuples()})
    bank = bank_scores().set_index(["task_id", "model_id"])["quality"]
    return summary([{"task_id": t, "model_id": m, "passed_the_second_time": r["passed"],
                     "seconds": r["solution_seconds"], "bank": int(bank[t, m])} for (t, m), r in done.items()])


def of_claude(gate: str = "2B") -> dict:
    """The same for Claude's answers of one gate. The grades table is brought in line with the record afterwards."""
    store, config = Store(gate), load_config()
    built = tables.build(config, store)
    finals = final_answers(config, built["requests"], built["responses"]).set_index("request_id", drop=False)
    stopped = [(t, a) for t, a in stopped_by_the_limit([json.loads(x) for x in record_file(
        store).read_text().splitlines()]) if a in finals.index and finals.at[a, "gate"] == gate]
    texts = answer_texts(store, finals[finals["request_id"].isin([a for _, a in stopped])].reset_index(drop=True))
    done = repeat(record_file(store), stopped, {(t, a): texts[a] for t, a in stopped})
    outcome = {a: to_grade(r).outcome for (_, a), r in done.items()}
    grades = tables.read_rows(store, "grades")
    current = [g for g in grades if outcome.get(g["request_id"], g["outcome"]) == g["outcome"]]
    if len(current) < len(grades):
        tables.write(store, "grades", current)
        grade_all(config, store, load_evaluations(load_bank("tasks")))  # reads them from the record, grades nothing
    return summary([{"task_id": t, "run": finals.at[a, "run"], "arm": finals.at[a, "arm"],
                     "sample_index": int(finals.at[a, "sample_index"]), "passed_the_second_time": r["passed"],
                     "seconds": r["solution_seconds"]} for (t, a), r in done.items()])


def main(gate: str = "2B") -> None:
    run = Run(__file__)
    if gate == "2B":
        found = {"seconds_per_test": TIMEOUT_SECONDS, "bank": of_the_bank(), "claude": of_claude()}
        run.write("live/time_limit_again", found)
    else:
        found = {"seconds_per_test": TIMEOUT_SECONDS, "gate": gate, "claude": of_claude(gate)}
        run.write(f"live/time_limit_again_{gate.lower()}", found)
    for name in (n for n in ("bank", "claude") if n in found):
        print(f"{name}: {found[name]['passed_the_second_time']} of {found[name]['answers']} passed the second time")


if __name__ == "__main__":
    main(*sys.argv[1:])
