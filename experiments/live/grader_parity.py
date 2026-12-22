"""Do our graders give the bank's own answers the bank's own scores?

Writes results/live/grader_parity.json. The multiple-choice part is computed here from data/live/bank. The
coding part is read from the answers that `python -m tollgate.live grade-bank-code` graded in containers,
and it needs Docker once, to run the slow answers again. Every multiple-choice disagreement is saved with
the end of its answer under data/live/parity, which is git-ignored.
"""

import json
import re

import pandas as pd

from tollgate.data.response_bank import SPLITS, processed_path
from tollgate.live.bank import load_bank, load_manifest
from tollgate.live.code_grader import (
    CODE_GRADER,
    CODE_VERSION,
    IMAGE,
    TIMEOUT_SECONDS,
    Answer,
    grade_many,
    read_record,
    to_grade,
)
from tollgate.live.config import LIVE_DATA
from tollgate.live.docker import docker
from tollgate.live.grading import MCQ_GRADER, MCQ_VERSION, grade_choice, read_letter
from tollgate.results import Run

OUT = LIVE_DATA / "parity"
MCQ_TARGET, CODE_TARGET = 0.995, 0.98
SHORT_LIMIT = 3  # seconds per test, half the real limit. For the slow-answer check only, never for a grade.
THE_ANSWER = re.compile(r"(?i:the answer is)\s*(?:\(([A-Za-z])\)|\(?([A-Z])\)?(?![A-Za-z]))")
DECORATED = re.compile(r"(?i:answer is)\s*[*_$\\ ({a-z]*\(?([A-J])\)?[*_$})]*\W*$")


def agreement(cells: pd.DataFrame, mine: str = "mine") -> dict:
    same = cells[mine] == cells["quality"]
    return {"cells": len(cells), "agree": int(same.sum()), "agreement": float(same.mean())}


def summary(cells: pd.DataFrame) -> dict:
    mine, bank = cells["mine"], cells["quality"]
    split = cells["task_id"].map(load_manifest().set_index("task_id")["split"])
    return {
        **agreement(cells),
        "per_model": {m: agreement(g) for m, g in cells.groupby("model_id", observed=True)},
        "per_split": {s: agreement(g) for s, g in cells.groupby(split)},
        "counts": {f"ours_{a}_bank_{b}": int(((mine == a) & (bank == b)).sum()) for a in (0, 1) for b in (0, 1)},
    }


def bank_scores() -> pd.DataFrame:
    scores = pd.concat([pd.read_parquet(processed_path("scores", s)) for s in SPLITS])
    return scores[["task_id", "model_id", "quality"]]


def cause(text: str, finish_reason: str) -> str:
    if finish_reason == "length":
        return "cut off, and the bank scores a cut-off answer 0"
    if not THE_ANSWER.search(text):
        return "says 'the correct answer is' or 'the best answer is', and the bank wants 'the answer is'"
    return "unexplained"


def multiple_choice() -> dict:
    tasks = load_bank("tasks").query("family == 'mmlu_pro'").set_index("task_id")["evaluation"].map(json.loads)
    cells = load_bank("responses").query("family == 'mmlu_pro'").merge(bank_scores(), on=["task_id", "model_id"],
                                                                       validate="one_to_one")
    cells["key"] = cells["task_id"].map(tasks.str["answer"])
    cells["labels"] = cells["task_id"].map(tasks.str["labels"])
    rows = list(zip(cells["text"], cells["finish_reason"], cells["key"], cells["labels"], strict=True))
    cells["letter"] = [read_letter(text, labels) for text, _, _, labels in rows]
    cells["mine"] = (cells["letter"] == cells["key"]).astype(int)
    # What the live runs do on top of reading the letter: a cut-off answer is 0. The bank calls that "length".
    cells["live"] = [grade_choice(text, "max_tokens" if finish == "length" else "end_turn", key, labels).quality
                     for text, finish, key, labels in rows]
    strict = [[x for x in ((m.group(1) or m.group(2)).upper() for m in THE_ANSWER.finditer(text or "")) if x in labels]
              for text, _, _, labels in rows]
    cells["strict"] = [int(bool(found) and found[-1] == key) for found, key in zip(strict, cells["key"], strict=True)]

    wrong = cells[cells["mine"] != cells["quality"]].copy()
    wrong["cause"] = [cause(t, f) for t, f in zip(wrong["text"], wrong["finish_reason"], strict=True)]
    wrong["tail"] = wrong["text"].str[-400:]
    wrong[["task_id", "model_id", "key", "letter", "quality", "mine", "finish_reason", "cause", "tail"]].to_csv(
        OUT / "mcq_disagreements.csv", index=False)

    unread = cells[cells["letter"].isna() & cells["text"].notna()]
    decorated = unread["text"].str.extract(DECORATED)[0]
    cut = cells[cells["finish_reason"] == "length"]
    return {
        "grader": MCQ_GRADER, "grader_version": MCQ_VERSION, "target": MCQ_TARGET,
        "rule": "the last 'answer is (X)', any case, parentheses optional, X one of the options",
        "tasks": int(cells["task_id"].nunique()), **summary(cells),
        "disagreement_causes": wrong["cause"].value_counts().to_dict(),
        "with_the_cut_off_rule": agreement(cells, "live"),
        "a_stricter_rule_not_used": {"rule": "the last 'the answer is (X)'", **agreement(cells, "strict")},
        "no_letter_read": {
            "answers": len(unread), "bank_scores_1": int(unread["quality"].sum()),
            "end_in_a_decorated_letter": int(decorated.notna().sum()),
            "of_those_the_right_letter": int((decorated == unread["key"]).sum()),
        },
        "no_text": {"cells": int(cells["text"].isna().sum()),
                    "bank_scores_1": int(cells.loc[cells["text"].isna(), "quality"].sum())},
        "cut_off": {"cells": len(cut), "bank_scores_1": int(cut["quality"].sum())},
    }


def code_cells() -> pd.DataFrame:
    """Our grade and the bank's for each of the bank's coding answers."""
    record = read_record(OUT / f"code_cells_{CODE_VERSION}.jsonl").values()
    cells = pd.DataFrame([{"task_id": r["task_id"], "model_id": r["answer_id"], "mine": to_grade(r).quality,
                           "outcome": to_grade(r).outcome, "seconds": r["solution_seconds"], "tests": r["tests"],
                           "tests_run": r["tests_run"], "error": r["error"],
                           "container_seconds": r["container_seconds"]} for r in record])
    cells = cells.merge(bank_scores(), on=["task_id", "model_id"], validate="one_to_one")
    cells["difficulty"] = cells["task_id"].map(load_manifest().set_index("task_id")["subset"])
    answers = load_bank("responses").query("family == 'livecodebench'")
    if len(cells) != len(answers):
        raise SystemExit(f"{len(cells)} of {len(answers)} coding answers are graded, run grade-bank-code first")
    return cells.merge(answers[["task_id", "model_id", "text"]], on=["task_id", "model_id"], validate="one_to_one")


def slow_answers(cells: pd.DataFrame) -> dict:
    """Was the bank's machine slower than this one?

    An answer near the time limit can pass here and fail there. So every answer that passed here is asked a
    harder question: does it also pass with half the time? Answers that needed less than that in total must,
    so only the others are run again. If speed is the cause, the bank failed the ones that now fail.
    """
    passed = cells[cells["mine"] == 1]
    slow = passed[passed["seconds"] >= SHORT_LIMIT]
    jobs = [(task, [Answer(r.model_id, r.text) for r in g.itertuples()]) for task, g in slow.groupby("task_id")]
    again = grade_many(jobs, OUT / f"code_cells_{CODE_VERSION}_limit{SHORT_LIMIT}.jsonl", workers=1,
                       seconds=SHORT_LIMIT)
    fails = pd.Series([not again[t, m]["passed"] if (t, m) in again else False
                       for t, m in zip(passed["task_id"], passed["model_id"], strict=True)], index=passed.index)
    table = {f"{'over' if over else 'within'}_the_short_limit_bank_{b}":
             int(((fails == over) & (passed["quality"] == b)).sum()) for over in (True, False) for b in (0, 1)}
    return {"short_limit_seconds": SHORT_LIMIT, "passed_here": len(passed), "run_again": len(slow), **table}


def coding() -> dict:
    cells = code_cells()
    wrong = cells[cells["mine"] != cells["quality"]]
    by_outcome = cells.groupby("outcome")["quality"].agg(["size", "sum"])
    # Answers to one task share a container, and so its time.
    containers = cells.drop_duplicates(["task_id", "container_seconds"])["container_seconds"].dropna()
    limit = cells[cells["outcome"] == "time_limit"]
    return {
        "grader": CODE_GRADER, "grader_version": CODE_VERSION, "target": CODE_TARGET,
        "rule": "LiveCodeBench's own extractor and metric, every public and private test must pass",
        "seconds_per_test": TIMEOUT_SECONDS, "tasks": int(cells["task_id"].nunique()), **summary(cells),
        "per_difficulty": {d: agreement(g) for d, g in cells.groupby("difficulty")},
        "outcomes": {o: {"answers": int(r["size"]), "bank_scores_1": int(r["sum"])} for o, r in by_outcome.iterrows()},
        "time_limit": {"answers": len(limit), "bank_scores_1": int(limit["quality"].sum())},
        "every_pass_ran_every_test": bool((cells["tests_run"] == cells["tests"])[cells["mine"] == 1].all()),
        "slow_answers": slow_answers(cells),
        "disagreements": wrong[["task_id", "model_id", "difficulty", "mine", "quality", "outcome", "seconds",
                                "tests"]].rename(columns={"quality": "bank"}).to_dict("records"),
        "evaluator_seconds": float(containers.sum()), "longest_task_seconds": float(containers.max()),
        "containers_at_a_time": 1,
        "image": IMAGE, "image_bytes": int(docker("image", "inspect", IMAGE, "--format", "{{.Size}}").stdout),
    }


def main() -> None:
    run = Run(__file__)
    OUT.mkdir(parents=True, exist_ok=True)
    parts = {"mmlu_pro": multiple_choice(), "livecodebench": coding()}
    for family, part in parts.items():
        print(f"{family}: {part['agree']} of {part['cells']} agree, {100 * part['agreement']:.3f}%, "
              f"target {100 * part['target']:.1f}%")
    run.write("live/grader_parity", parts)


if __name__ == "__main__":
    main()
