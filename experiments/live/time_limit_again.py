"""Grade the bank's answers that the time limit stopped once more, on a quiet machine.

On Dec 22 the Mac ran out of memory while the containers were grading. A machine that swaps can turn a pass into a
time-out, and never a time-out into a pass. So every answer that was stopped by the limit since Gate 2A is graded
again with the same grader and the same 6 seconds, one container at a time. The new result is appended to the record,
where the last one counts. The first one stays in the file. Writes results/live/time_limit_again.json.
"""

import json

from tollgate.live.bank import load_bank
from tollgate.live.code_grader import CODE_VERSION, Answer, grade_many, read_record
from tollgate.live.ledger import append_line
from tollgate.live.parity import FOLDER, bank_scores
from tollgate.results import Run

RECORD = FOLDER / f"code_cells_{CODE_VERSION}.jsonl"
AGAIN = FOLDER / f"code_cells_{CODE_VERSION}_again.jsonl"
GATE_2A_ANSWERS = 1940
TIME_LIMIT = -3


def main() -> None:
    run = Run(__file__)
    first = [json.loads(line) for line in RECORD.read_text().splitlines()][GATE_2A_ANSWERS:]
    stopped = [(r["task_id"], r["answer_id"]) for r in first if r["error_code"] == TIME_LIMIT and not r.get("again")]
    text = {(r.task_id, r.model_id): r.text or "" for r in load_bank("responses").itertuples()}
    jobs = {}
    for task, model in stopped:
        jobs.setdefault(task, []).append(Answer(model, text[task, model]))
    grade_many(jobs.items(), AGAIN, workers=1)
    done, bank = read_record(AGAIN), bank_scores().set_index(["task_id", "model_id"])["quality"]
    have = {(r["task_id"], r["answer_id"]) for r in first if r.get("again")}
    for key in stopped:
        if key not in have:
            append_line(RECORD, json.dumps({**done[key], "again": True}))
    rows = [{"task_id": t, "model_id": m, "passed_the_second_time": done[t, m]["passed"],
             "seconds": done[t, m]["solution_seconds"], "bank": int(bank[t, m])} for t, m in stopped]
    run.write("live/time_limit_again", {
        "answers": len(rows), "passed_the_second_time": sum(r["passed_the_second_time"] for r in rows),
        "seconds_per_test": 6, "rows": rows})
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
