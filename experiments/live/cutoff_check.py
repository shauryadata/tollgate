"""Is an Opus arm cut off too often to be scored fairly? Writes results/live/cutoff_check.json.

An answer that reaches max_tokens scores 0, even if the model was on its way to the right answer. An arm that is
cut off often would look worse than it is, and dearer than it is worth. This rule was committed before any Claude
answer existed:

  In P1, Opus at `xhigh` first answers only the first 20 tasks of each family. If 2 or more of the 20 are cut off
  in either family, `high` takes its place in every run and passes the same test first. If `high` fails too,
  `medium` takes its place, as in the gate's original plan.

2 of 20 is one in ten. Four of the bank's five models were cut off less often than that in both families, and the
fifth about as often on coding (`share_cut_off_in_the_bank`).
"""

import pandas as pd

from tollgate.data.response_bank import SPLITS, processed_path
from tollgate.live.bank import load_manifest
from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.report import load_tables
from tollgate.results import Run

FIRST, TOO_MANY = 20, 2
CANDIDATES = ("opus-xhigh", "opus-high")
RULE = f"replace the arm if {TOO_MANY} or more of its first {FIRST} answers in either family reach max_tokens"


def bank_rates(tasks: pd.DataFrame) -> dict:
    """How often each of the bank's models was cut off, on every task of the manifest."""
    answers = pd.concat([pd.read_parquet(processed_path("responses", s)) for s in SPLITS])
    answers = answers[answers["task_id"].isin(tasks["task_id"])]
    share = (answers["finish_reason"] == "length").groupby([answers["family"], answers["model_id"]]).mean()
    return {family: share[family].to_dict() for family in ("mmlu_pro", "livecodebench")}


def first_answers(scores: pd.DataFrame, tasks: pd.DataFrame, arm: str, limits: dict) -> dict:
    """The arm's P1 answers to the first tasks of each family, in the order of the manifest."""
    out = {}
    for family, limit in limits.items():
        first = tasks[(tasks["split"] == "cal") & (tasks["family"] == family)].sort_values("order").head(FIRST)
        mine = scores[(scores["run"] == "p1") & (scores["arm"] == arm) & scores["task_id"].isin(first["task_id"])]
        cut, tokens = int((mine["stop_reason"] == "max_tokens").sum()), mine["output_tokens"]
        out[family] = {"answers": len(mine), "cut_off": cut, "max_tokens": limit, "too_many": cut >= TOO_MANY,
                       "output_tokens_median": tokens.median(), "output_tokens_max": tokens.max()}
    return out


def main() -> None:
    run = Run(__file__)
    config, tasks = load_config(), load_manifest()
    scores = load_tables()["pilot_scores"] if (LIVE_RESULTS / "pilot_scores.csv").exists() else None
    tried = {}
    for arm in CANDIDATES if scores is not None else ():
        found = first_answers(scores, tasks, arm, config.max_tokens)
        if all(f["answers"] == FIRST for f in found.values()):
            tried[arm] = {"families": found, "replace": any(f["too_many"] for f in found.values())}
            print(arm, {f: f"{r['cut_off']} of {r['answers']} cut off" for f, r in found.items()},
                  "replace it" if tried[arm]["replace"] else "keep it")
    run.write("live/cutoff_check", {"rule": RULE, "first": FIRST, "too_many": TOO_MANY, "tried": tried,
                                    "share_cut_off_in_the_bank": bank_rates(tasks)})


if __name__ == "__main__":
    main()
