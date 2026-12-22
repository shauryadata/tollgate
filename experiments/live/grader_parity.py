"""Do our graders give the bank's own answers the bank's own scores?

Writes results/live/grader_parity.json. The multiple-choice part is computed here from data/live/bank. The
coding part is read from the cells that `python -m tollgate.live grade-bank-code` graded in containers.
Every disagreement is saved with the end of its answer under data/live/parity, which is git-ignored.
"""

import json
import re

import pandas as pd

from tollgate.data.response_bank import SPLITS, processed_path
from tollgate.live.bank import load_bank
from tollgate.live.config import LIVE_DATA
from tollgate.live.grading import MCQ_GRADER, MCQ_VERSION, grade_choice, read_letter
from tollgate.results import Run

OUT = LIVE_DATA / "parity"
MCQ_TARGET, CODE_TARGET = 0.995, 0.98
THE_ANSWER = re.compile(r"(?i:the answer is)\s*(?:\(([A-Za-z])\)|\(?([A-Z])\)?(?![A-Za-z]))")
DECORATED = re.compile(r"(?i:answer is)\s*[*_$\\ ({a-z]*\(?([A-J])\)?[*_$})]*\W*$")


def agreement(cells: pd.DataFrame, mine: str = "mine") -> dict:
    same = cells[mine] == cells["quality"]
    return {"cells": len(cells), "agree": int(same.sum()), "agreement": float(same.mean())}


def summary(cells: pd.DataFrame) -> dict:
    mine, bank = cells["mine"], cells["quality"]
    return {
        **agreement(cells),
        "per_model": {m: agreement(g) for m, g in cells.groupby("model_id", observed=True)},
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


def main() -> None:
    run = Run(__file__)
    OUT.mkdir(parents=True, exist_ok=True)
    choice = multiple_choice()
    print(f"mmlu_pro: {choice['agree']} of {choice['cells']} agree, {100 * choice['agreement']:.3f}%")
    run.write("live/grader_parity", {"mmlu_pro": choice})


if __name__ == "__main__":
    main()
