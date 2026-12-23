"""This project's own wording: the question stays as it is, and nothing asks for reasoning."""

import re

import pandas as pd
import pytest

from tollgate.live import prompts as P
from tollgate.live.bank import BANK_DIR, load_bank, load_manifest
from tollgate.live.config import MMLU_IN_USE, PROMPTS_FILE, load_config
from tollgate.paths import ROOT

CONFIG = load_config()
TEMPLATE = CONFIG.prompts["answer_only"].template
EXAMPLE = "Question:\nAn example.\nOptions:\nA. 1\nB. 2\nAnswer: Let's think step by step. The answer is (B)."
QUESTION = "Question:\nWhat is {category}? Question: which {question}?\n\nOptions:\nA. 10 mm\nB. two\nlines"
BANKS = f"Think step by step.\n\n{EXAMPLE}\n\n{EXAMPLE}\n\n{QUESTION}\nAnswer: Let's think step by step."


def test_the_template_is_the_one_in_the_resume_prompt_word_for_word():
    page = (ROOT / "docs/gates/GATE-2B-RESUME-PROMPT.md").read_text()
    block = page[page.index("**1. The MMLU-Pro prompt.**"):].split("```")[1].strip("\n")
    placeholder = re.search(r"\{the question and its options.*?\}", block).group()
    assert TEMPLATE == block.replace(placeholder, "{question}")


def test_the_question_keeps_every_character_and_the_rest_is_ours():
    assert P.question_of(BANKS) == QUESTION
    text = P.fill(TEMPLATE, "law", BANKS)
    assert text == (f"The following is a multiple choice question about law.\n\n{QUESTION}\n\nReply with one line and "
                    "nothing else: the answer is (X), where X is the letter of the correct option.")
    assert "example" not in text.lower() and "step" not in text


@pytest.mark.parametrize("prompt", ["", QUESTION, BANKS + " The answer is (A).", BANKS.replace("\n\nQuestion:", " Q:")])
def test_a_prompt_of_another_shape_is_an_error_and_not_a_guess(prompt):
    with pytest.raises(P.PromptError, match="does not end like"):
        P.question_of(prompt)


def test_our_words_ask_for_the_answer_and_for_nothing_else():
    asks = r"step|reason|explain|think|show|why|how|work"
    assert not re.search(asks, TEMPLATE, re.I)


def test_only_tasks_in_use_are_built():
    tasks = pd.DataFrame({"task_id": ["m:1", "m:2", "c:1"], "family": ["mmlu_pro", "mmlu_pro", "livecodebench"],
                          "subset": ["law", "math", "easy"], "order": [0, MMLU_IN_USE, 0]})
    built = P.build(CONFIG, tasks, {"m:1": BANKS, "m:2": BANKS, "c:1": "Write a program."})
    assert set(built) == {"bank", "answer_only"} and list(built["answer_only"]) == ["m:1"]
    assert built["bank"]["c:1"] == "Write a program."


def test_a_prompt_that_is_not_the_committed_one_stops_everything(tmp_path):
    built = {"bank": {"m:1": BANKS}, "answer_only": {"m:1": P.fill(TEMPLATE, "law", BANKS)}}
    file = tmp_path / "live_prompts.csv"
    with pytest.raises(P.PromptError):
        P.committed(built, file)
    P.hashes(built).to_csv(file, index=False)
    assert P.committed(built, file) is built
    with pytest.raises(P.PromptError, match="are not the ones in live_prompts.csv"):
        P.committed({**built, "answer_only": {"m:1": built["answer_only"]["m:1"] + "\n"}}, file)


def test_the_committed_hashes_cover_the_tasks_in_use():
    table, m = pd.read_csv(PROMPTS_FILE), load_manifest()
    mine = m[(m["family"] == "mmlu_pro") & (m["order"] < MMLU_IN_USE)]
    assert table.columns.tolist() == P.COLUMNS and set(table["prompt"]) == {"answer_only"}
    assert table["task_id"].tolist() == mine["task_id"].tolist() and len(table) == 128 + 4000
    assert table["prompt_sha256"].str.fullmatch(r"[0-9a-f]{64}").all() and table["prompt_sha256"].is_unique
    assert not set(table["prompt_sha256"]) & set(m["prompt_sha256"])


@pytest.mark.data
@pytest.mark.skipif(not (BANK_DIR / "tasks_eval.parquet").exists(), reason="the bank's prompts are not here")
def test_every_built_prompt_has_the_committed_hash():
    tasks = load_bank("tasks")
    bank = dict(zip(tasks["task_id"], tasks["prompt"], strict=True))
    built = P.committed(P.build(CONFIG, load_manifest(), bank))["answer_only"]
    for task, text in built.items():
        question = P.question_of(bank[task])
        assert question in text and bank[task].endswith("\n\n" + question + P.END)
        assert text.count("\nOptions:\n") == question.count("\nOptions:\n") and "Answer: Let's think" not in text
