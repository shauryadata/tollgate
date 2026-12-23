"""The judge check: can a cheap model tell whether an answer ends on the right letter?

The deterministic grader already knows, so its scores are the labels and the judge is what gets tested. The
judge goes through the same ledger, cap, and batch code as every other run. Its verdicts are compared with the
scores and never become scores.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.live import tables
from tollgate.live.config import LIVE_RESULTS, Config, RunSpec
from tollgate.live.export import NotGraded, graded_answers
from tollgate.live.grade import answer_texts, final_answers
from tollgate.live.report import share
from tollgate.live.store import Store

RUN, FAMILY = "judge", "verdict"
# The letter comes first, so the judge reads before it compares. No field asks for its reasoning, because the
# API may refuse that.
FORMAT = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {"final_letter": {"type": "string", "enum": [*"ABCDEFGHIJ", "none"]},
                   "matches": {"type": "boolean"}},
    "required": ["final_letter", "matches"],
    "additionalProperties": False,
}}
PROMPT = """\
Below is an answer that a model gave to a multiple-choice question. You do not see the question, and it does not \
matter whether the answer is right.

First find the letter that the answer settles on at its end. If it settles on several in turn, the last one \
counts. If it never settles on a letter, that is "none".

Then compare it with the reference letter. They match only if they are the same letter.

<answer>
{answer}
</answer>

Reference letter: {key}
"""
RESAMPLES = 10_000
GRADER, JUDGE = ("right", "wrong", "no_letter"), ("match", "no_match", "no_verdict")


# What to ask.


def judge_config(config: Config) -> Config:
    """The same settings with the judge as the only run, so nothing about sending or paying is special."""
    j = config.judge
    arm, size = config.arms[j["arm"]], {FAMILY: j["answers"]}
    arm = replace(arm, guess_output_tokens={**arm.guess_output_tokens, FAMILY: j["guess_output_tokens"]})
    run = RunSpec(id=RUN, gate=j["gate"], purpose="Does a cheap judge agree with the deterministic grader?",
                  mode="batch", arms=(arm.id,), sample_index=0, tasks=size, prompt={FAMILY: RUN})
    caps = {**config.caps, "gate": j["gate"], "usd": config.cap(j["gate"])}
    return replace(config, caps=caps, runs={RUN: run}, arms={**config.arms, arm.id: arm}, formats={FAMILY: FORMAT},
                   max_tokens={**config.max_tokens, FAMILY: j["max_tokens"]})


def draw(config: Config, answers: pd.DataFrame) -> pd.DataFrame:
    """Every answer the grader scored 0, parse failures included, and right ones at random up to the size.

    A plain random draw would hold few wrong answers, too few to say whether the judge lets them pass.
    """
    j = config.judge
    pool = answers[(answers["family"] == "mmlu_pro") & answers["run"].isin(j["from_runs"])].sort_values("custom_id")
    if len(pool) < j["answers"]:
        raise NotGraded(f"the judge needs {j['answers']} graded answers and there are {len(pool)}")
    missed, right = pool[pool["quality"] == 0], pool[pool["quality"] == 1]
    rng = np.random.default_rng(j["seed"])
    picked = right.iloc[rng.choice(len(right), j["answers"] - len(missed), replace=False)]
    drawn = pd.concat([missed, picked])
    return drawn.iloc[rng.permutation(len(drawn))].reset_index(drop=True)


def judge_prompts(answers: pd.DataFrame, store: Store, evaluations: dict[str, dict]) -> dict[str, str]:
    """The judge sees the visible answer and the reference letter. It does not see the question."""
    texts = answer_texts(store, answers)
    return {a.custom_id: PROMPT.format(answer=texts.get(a.request_id, ""), key=evaluations[a.task_id]["answer"])
            for a in answers.itertuples()}


def task_list(answers: pd.DataFrame) -> pd.DataFrame:
    """The drawn answers in the shape of the manifest, which is what the runner reads."""
    places = range(len(answers))
    return pd.DataFrame({"task_id": answers["custom_id"], "family": FAMILY, "split": "cal", "order": places,
                         "task_index": places})


# What came back.


def read_verdict(text: str | None, stop_reason: str | None) -> tuple[str | None, bool | None]:
    """(letter, matches). The API promises valid JSON only for an answer that ended normally."""
    if stop_reason != "end_turn":
        return None, None
    verdict = json.loads(text)
    letter = verdict["final_letter"].upper()  # the API may change the case of an enum value
    return (None if letter == "NONE" else letter), verdict["matches"]


def verdict_table(config: Config, store: Store, evaluations: dict[str, dict]) -> pd.DataFrame:
    """One row per judged answer: what the grader found and what the judge said. No text and no answer key."""
    answers = draw(config, graded_answers(config, store))
    prompts = judge_prompts(answers, store, evaluations)
    ended = final_answers(config, tables.read(store, "requests"), tables.read(store, "responses"), (FAMILY,))
    asked = dict(zip(ended["task_id"], ended["prompt_sha256"], strict=True))
    missing = sum(asked.get(a) != hashlib.sha256(p.encode()).hexdigest() for a, p in prompts.items())
    if missing:
        raise ValueError(f"{missing} of {len(prompts)} drawn answers have no verdict on exactly this prompt")
    texts, verdicts = answer_texts(store, ended), {v.task_id: v for v in ended.itertuples()}
    rows = []
    for a in answers.itertuples():
        v, key = verdicts[a.custom_id], evaluations[a.task_id]["answer"]
        letter, matches = read_verdict(texts.get(v.request_id), v.stop_reason)
        rows.append({
            "answer": a.custom_id, "task_id": a.task_id, "arm": a.arm, "run": a.run,
            "grader": "right" if a.quality else "wrong" if a.parse_ok else "no_letter",
            "grader_letter": a.parsed_answer,
            "judge": "no_verdict" if matches is None else "match" if matches else "no_match",
            "judge_letter": letter, "contradicts_its_letter": matches is not None and matches != (letter == key),
            "stop_reason": v.stop_reason, "input_tokens": v.input_tokens, "output_tokens": v.output_tokens,
            "billed_cost_usd": v.billed_cost_usd})
    return pd.DataFrame(rows)


def export_verdicts(config: Config, store: Store, evaluations: dict[str, dict],
                    folder: Path = LIVE_RESULTS) -> list[Path]:
    """Write the small table that goes into git, once the judge has run."""
    if not (tables.build(config, store)["requests"]["family"] == FAMILY).any():
        return []
    out = folder / "judge_verdicts.csv"
    verdict_table(config, store, evaluations).to_csv(out, index=False, float_format="%.10g", lineterminator="\n")
    return [out]


# How well the judge did, from the committed table alone.


def kappa(counts: np.ndarray) -> np.ndarray:
    """Cohen's kappa of 2 x 2 tables in the last two axes: agreement beyond what the totals alone would give."""
    n = counts.sum((-2, -1))
    observed = np.trace(counts, axis1=-2, axis2=-1) / n
    chance = (counts.sum(-1) * counts.sum(-2)).sum(-1) / n**2
    return (observed - chance) / (1 - chance)


def kappa_with_interval(questions: pd.Series, grader_yes: pd.Series, judge_yes: pd.Series, seed: int) -> dict:
    """The 95% interval resamples questions and not answers, because answers to one question are alike."""
    codes, names = pd.factorize(questions)
    counts = np.zeros((len(names), 2, 2))
    np.add.at(counts, (codes, grader_yes.astype(int), judge_yes.astype(int)), 1)
    times = np.random.default_rng(seed).multinomial(len(names), np.full(len(names), 1 / len(names)), RESAMPLES)
    low, high = np.quantile(kappa(np.tensordot(times, counts, axes=1)), [0.025, 0.975])
    return {"value": float(kappa(counts.sum(0))), "low": low, "high": high, "resamples": RESAMPLES}


def judge_check(verdicts: pd.DataFrame, scores: pd.DataFrame, config: Config) -> dict:
    j = config.judge
    table = pd.crosstab(verdicts["grader"], verdicts["judge"]).reindex(index=GRADER, columns=JUDGE, fill_value=0)
    pool = scores[(scores["family"] == "mmlu_pro") & scores["run"].isin(j["from_runs"])]["quality"]
    given = verdicts[verdicts["judge"] != "no_verdict"]
    grader_yes, judge_yes = given["grader"] == "right", given["judge"] == "match"
    agree = grader_yes == judge_yes
    on = {"scored_1": share(agree[grader_yes].sum(), grader_yes.sum()),
          "scored_0": share(agree[~grader_yes].sum(), (~grader_yes).sum())}
    unread = verdicts["grader"] == "no_letter"
    letters = given[["grader_letter", "judge_letter"]].fillna("none")
    listed = ["answer", "grader", "grader_letter", "judge", "judge_letter"]
    return {
        "judge": {"arm": j["arm"], "model": config.arms[j["arm"]].model}, "seed": j["seed"],
        "answers": len(verdicts), "questions": verdicts["task_id"].nunique(),
        "pool": {"answers": len(pool), "scored_1": int((pool == 1).sum()), "scored_0": int((pool == 0).sum())},
        "confusion": {g: {k: int(table.loc[g, k]) for k in JUDGE} for g in GRADER},
        "agreement": share(agree.sum(), len(given)), "agreement_on": on,
        "agreement_weighted_to_the_pool": float((pool == 1).mean() * on["scored_1"]["share"]
                                                + (pool == 0).mean() * on["scored_0"]["share"]),
        "kappa": kappa_with_interval(given["task_id"], grader_yes, judge_yes, j["seed"]),
        "parse_failures": {"answers": int(unread.sum()),
                           "judge_would_score_correct": int((verdicts[unread]["judge"] == "match").sum()),
                           "verdicts": verdicts.loc[unread, listed].to_dict("records")},
        "same_letter": share((letters["grader_letter"] == letters["judge_letter"]).sum(), len(given)),
        "contradicts_its_letter": int(verdicts["contradicts_its_letter"].sum()),
        "disagreements": given.loc[~agree, listed].to_dict("records"),
        "input_tokens_mean": float(verdicts["input_tokens"].mean()),
        "output_tokens_mean": float(verdicts["output_tokens"].mean()),
    }
