"""The bank's own answers under this repo's frozen graders, next to the scores that the bank gives them.

Two uses. The parity check asks whether our graders give the bank's answers the bank's scores. And every analysis
that puts the bank's models beside Claude arms grades both with the same graders, so the table for it is made here.
"""

from __future__ import annotations

import json

import pandas as pd

from tollgate.data import response_bank
from tollgate.data.response_bank import SPLITS, processed_path
from tollgate.live.bank import load_bank, load_manifest
from tollgate.live.code_grader import CODE_VERSION, read_record, to_grade
from tollgate.live.config import LIVE_DATA, MMLU_IN_USE
from tollgate.live.grading import grade_choice, read_letter

FOLDER = LIVE_DATA / "parity"
KEYS = ["task_id", "model_id"]
ONE_RULER = [*KEYS, "quality_ours", "quality_bank", "cut_off", "cost_usd", "cost_filled", "input_tokens",
             "output_tokens"]


def tasks_of_gate_2a(manifest: pd.DataFrame) -> pd.DataFrame:
    return manifest[(manifest["family"] != "livecodebench") | (manifest["order"] < 300)]


def tasks_in_use(manifest: pd.DataFrame) -> pd.DataFrame:
    """Every calibration task, all coding tasks, and the evaluation tasks of MMLU-Pro that Gate 2B uses."""
    m = manifest
    return m[(m["split"] == "cal") | (m["family"] == "livecodebench") | (m["order"] < MMLU_IN_USE)]


def bank_scores() -> pd.DataFrame:
    scores = pd.concat([pd.read_parquet(processed_path("scores", s)) for s in SPLITS])
    return scores[[*KEYS, "quality"]]


def answers_to(tasks: pd.DataFrame, family: str) -> pd.DataFrame:
    wanted = set(tasks.loc[tasks["family"] == family, "task_id"])
    answers = load_bank("responses")
    return answers[answers["task_id"].isin(wanted)].merge(bank_scores(), on=KEYS, validate="one_to_one")


def choice_cells(tasks: pd.DataFrame) -> pd.DataFrame:
    """Each multiple-choice answer: `mine` is right if the letter is, `live` also gives a cut-off answer 0."""
    facts = load_bank("tasks").query("family == 'mmlu_pro'").set_index("task_id")["evaluation"].map(json.loads)
    cells = answers_to(tasks, "mmlu_pro")
    cells["key"], cells["labels"] = (cells["task_id"].map(facts.str[k]) for k in ("answer", "labels"))
    rows = list(zip(cells["text"], cells["finish_reason"], cells["key"], cells["labels"], strict=True))
    cells["letter"] = [read_letter(text, labels) for text, _, _, labels in rows]
    cells["mine"] = (cells["letter"] == cells["key"]).astype(int)
    # The bank calls a cut-off answer "length". The live runs call it "max_tokens".
    cells["live"] = [grade_choice(text, "max_tokens" if finish == "length" else "end_turn", key, labels).quality
                     for text, finish, key, labels in rows]
    return cells


def code_cells(tasks: pd.DataFrame) -> pd.DataFrame:
    """Each coding answer: `mine` is what the container found, `live` also gives a cut-off answer 0."""
    record = read_record(FOLDER / f"code_cells_{CODE_VERSION}.jsonl").values()
    graded = pd.DataFrame([{"task_id": r["task_id"], "model_id": r["answer_id"], "mine": to_grade(r).quality,
                            "outcome": to_grade(r).outcome, "seconds": r["solution_seconds"], "tests": r["tests"],
                            "tests_run": r["tests_run"], "error": r["error"],
                            "container_seconds": r["container_seconds"]} for r in record])
    answers = answers_to(tasks, "livecodebench")
    cells = graded.merge(answers, on=KEYS, validate="one_to_one")
    if len(cells) != len(answers):
        raise SystemExit(f"{len(cells)} of {len(answers)} coding answers are graded, run grade-bank-code first")
    cells["difficulty"] = cells["task_id"].map(tasks.set_index("task_id")["subset"])
    cells["live"] = cells["mine"].where(cells["finish_reason"] != "length", 0)
    return cells


def one_ruler(tasks: pd.DataFrame) -> pd.DataFrame:
    """The table for git: our grade, the bank's, and what the bank paid. No text.

    Our grade follows the rule of the live runs, so a cut-off answer is 0 whatever its text says. A cell without a
    billing record gets the model's mean cost in its family, as in Gate 1.
    """
    cells = pd.concat([choice_cells(tasks), code_cells(tasks)], ignore_index=True)
    costs = []
    for split in SPLITS:
        d = response_bank.load(split)
        costs += [pd.DataFrame({"task_id": d.task_id, "model_id": model, "cost_usd": d.C[:, j],
                                "cost_filled": d.cost_filled[:, j]}) for j, model in enumerate(d.models)]
    tokens = pd.concat([pd.read_parquet(processed_path("responses", s))[[*KEYS, "input_tokens", "output_tokens"]]
                        for s in SPLITS])
    cells = cells.merge(pd.concat(costs), on=KEYS, validate="one_to_one")
    cells = cells.merge(tokens, on=KEYS, how="left", validate="one_to_one")
    cells = cells.assign(quality_ours=cells["live"], quality_bank=cells["quality"].astype(int),
                         cut_off=cells["finish_reason"] == "length", place=cells["task_id"].map(
                             load_manifest().set_index("task_id")["task_index"]))
    for column in ("input_tokens", "output_tokens"):
        cells[column] = cells[column].astype("Int64")
    return cells.sort_values(["place", "model_id"])[ONE_RULER].reset_index(drop=True)
