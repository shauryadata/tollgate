"""The rules that flag a broken task read the task and nothing else. The examples here are made up."""

import inspect

import pandas as pd
import pytest

from tollgate.live import flags as F
from tollgate.live.bank import load_manifest
from tollgate.live.config import FLAGS_FILE
from tollgate.live.parity import tasks_in_use

PROMPT = """Think step by step.

Question:
An example.
Options:
A. 10:00 PM
B. 5
Answer: Let's think step by step. The answer is (B).

Question:
How long is it? Options: many.
Options:
A. 1 cm
B. two
lines
C. 10  mm
Answer: Let's think step by step."""


def test_options_come_from_the_last_question_only():
    assert F.options(PROMPT) == ["1 cm", "two lines", "10 mm"]
    with pytest.raises(ValueError, match="no option A"):
        F.options("Question:\nWhat?\nOptions:\nB. x\nAnswer: Let's think step by step.")


@pytest.mark.parametrize("texts, found", [
    (["10 mm", "1,000 nm", "10:00 PM", "$5.2 million"], ["10:00 PM"]),
    (["0.5", "2-Jan", "0.25", "1.5 x 10^-3"], ["2-Jan"]),
    (["3/4", "2022-05-06 00:00:00", "7/8", "1/16"], ["2022-05-06 00:00:00"]),
    (["5:00 AM", "6:00 AM", "7:30 AM", "9:00 AM"], []),       # the question asks for a time
    (["April 15", "April 13", "May 1", "3 days"], []),        # the question asks for a date
    (["1:2", "1:4", "1:16", "1:8"], []),                      # ratios
    (["at 10:00 PM", "5", "6", "7"], []),                     # a time inside a sentence is not damage
    (["The first of May", "12:30", "Nobody knows", "It never did"], []),
    (["5 of the 12 jurors voted to acquit him", "1:30", "2 of them did not vote at all, so", "7"], []),
])
def test_an_option_that_a_spreadsheet_turned_into_a_time_or_a_date(texts, found):
    assert F.damaged_options(texts) == found


def test_duplicates_need_the_same_text():
    assert F.duplicate_options(["m^2", "M^2", "5 m", "5 m", "x"]) == ["5 m"]
    assert F.duplicate_options(["m", "M"]) == []


@pytest.mark.parametrize("statement, flag", [
    ("If there are multiple such orders, you may print any of them.", F.ANY_ANSWER),
    ("Return the indices in any order.", F.ANY_ORDER),
    ("Note that the returned array may be in any order.", F.ANY_ORDER),
    ("Print any integer below 10 that is not N.", F.ANY_ORDER),
    ("You may do these operations in any order. Print the smallest cost.", None),
    ("Return the answer. The input is in any order.", None),
])
def test_statements_that_take_any_valid_answer(statement, flag):
    assert F.accepts_several(statement) == flag


def test_no_rule_can_see_an_answer_or_a_score():
    source = inspect.getsource(F)
    assert not [w for w in ("load_bank", "read_csv", "read_parquet", "quality", "scores", "evaluation[") if w in source]


def test_the_committed_list_names_tasks_in_use_and_known_rules():
    if not FLAGS_FILE.exists():
        pytest.skip("configs/live_flags.csv not built yet")
    table, in_use = pd.read_csv(FLAGS_FILE), tasks_in_use(load_manifest())
    assert in_use.groupby(["family", "split"]).size().to_dict() == {
        ("mmlu_pro", "cal"): 128, ("mmlu_pro", "eval"): 4000, ("livecodebench", "cal"): 88,
        ("livecodebench", "eval"): 967}
    assert set(table["task_id"]) <= set(in_use["task_id"]) and not table.duplicated(["task_id", "flag"]).any()
    assert table["rule"].tolist() == table["flag"].map(F.RULES).tolist()
    by_flag = table.groupby("flag")["task_id"].agg(set)
    assert by_flag[F.FROM_ANSWERS] == {"mmlu_pro:3725", "livecodebench:arc188_c"}
    assert "mmlu_pro:9685" in by_flag[F.DAMAGED] and "livecodebench:3344" in by_flag[F.MALFORMED]
    assert {"livecodebench:abc315_e", "livecodebench:arc191_c"} <= by_flag[F.ANY_ANSWER]
    assert not by_flag[F.FROM_ANSWERS] & set(table.loc[table["flag"] != F.FROM_ANSWERS, "task_id"])
