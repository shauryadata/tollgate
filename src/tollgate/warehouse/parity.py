"""Rebuild the plain tables of the reports from the marts in SQL, and compare them with the results files.

Every check has one or more queries in warehouse/analyses/parity/. A query reads marts only. Its rows are compared
with the rows that a results file holds, or with what the routing code gives where a table is in no results file.
A count must be equal. A number may differ by a relative 1e-9, which is what ten digits in the committed files
allow. Nothing here tunes a number: a check that fails names the rows and the columns that differ.

Run it after a build: `python -m tollgate.warehouse.parity`. With `--write` it also writes
results/warehouse/parity.json, which the report of the gate reads.
"""

from __future__ import annotations

import argparse
import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from tollgate import results
from tollgate.evaluate import frontier
from tollgate.live import effort as F
from tollgate.live import evaluation as E
from tollgate.live import routing as R
from tollgate.live.config import FLAGS_FILE, LIVE_RESULTS, MANIFEST_FILE, load_config
from tollgate.warehouse import DATABASE
from tollgate.warehouse import dbt as D
from tollgate.warehouse import plan as P

TOLERANCE = 1e-9
# A lower bound of an interval is exactly 0 when the share is 0. One side may compute 0 and the other 5e-20, which
# is the last bit of a number near 0.0004. No ratio can compare a number with 0, so 0 and a number this small are
# taken as the same. The rule is used only when one side is exactly 0.
ROUNDING_OF_ZERO = 1e-15
GATES = (("2A", "pilot"), ("2B", "evaluation"), ("2C", "effort"))  # a gate and the results file with its spend
SCORES = ("pilot_scores", "eval_scores", "eval_token_limit")
ARM_ROW_MEANS = ("input_tokens", "output_tokens", "thinking_tokens", "visible_tokens", "list_cost_usd",
                 "billed_cost_usd")
ARM_ROW_SHARES = ("thought", "truncated", "refused", "unparsed", "api_errors")


# How the results files write a number of a kind, as the columns that a query gives it.


def share(found: dict, name: str) -> dict:
    """`report.share`: a count out of a number, with its Wilson interval."""
    return {f"{name}_count": found["count"], f"{name}_of": found["of"], f"{name}_share": found["share"],
            f"{name}_low": found["low"], f"{name}_high": found["high"]}


def weighted(found: dict, name: str) -> dict:
    """`evaluation.weighted_share`: a share with weights, with its interval on the effective number of tasks."""
    return {f"{name}_share": found["share"], f"{name}_low": found["low"], f"{name}_high": found["high"]}


def mean(found: dict, name: str) -> dict:
    """`report.spread` without its quantiles, which are not plain."""
    return {f"{name}_n": found["n"], f"{name}_mean": found["mean"]}


def arm_row(found: dict) -> dict:
    """`report.arm_row` without its quantiles."""
    out = {"tasks": found["tasks"], **share(found["quality"], "quality")}
    for name in ARM_ROW_MEANS:
        out |= mean(found[name], name)
    for name in ARM_ROW_SHARES:
        out |= share(found[name], name)
    return out


@cache
def read(name: str) -> dict:
    return results.read(f"live/{name}")


@cache
def tables() -> dict[str, R.Table]:
    return P.tables()


@cache
def plans() -> dict:
    return P.plans()


# What each query must give. One function per query, in the order of the checks.


def answers_per_file() -> list[dict]:
    rows = []
    for name in SCORES:
        counts = pd.read_csv(LIVE_RESULTS / f"{name}.csv", usecols=["run"])["run"].value_counts()
        rows += [{"source_file": f"results/live/{name}.csv", "run": run, "answers": int(n)}
                 for run, n in counts.items()]
    return rows


def dimensions() -> list[dict]:
    config, manifest = load_config(), pd.read_csv(MANIFEST_FILE)
    retired = sum(1 for arm in config.arms.values() if arm.retired)
    gates = Counter(run.gate for run in config.runs.values())
    gates[config.judge["gate"]] += 1  # the judge's requests are a run of the spend table
    return ([{"what": "tasks", "part": f"{family}|{split}", "n": int(n)}
             for (family, split), n in manifest.groupby(["family", "split"]).size().items()]
            + [{"what": "flagged tasks", "part": "all", "n": int(pd.read_csv(FLAGS_FILE)["task_id"].nunique())},
               {"what": "arms", "part": "retired", "n": retired},
               {"what": "arms", "part": "on the menu", "n": len(config.arms) - retired}]
            + [{"what": "runs", "part": gate, "n": n} for gate, n in gates.items()])


def five_arms() -> list[dict]:
    return [{"workload": r["workload"], "arm": r["option"], "tasks": r["quality"]["tasks"],
             "effective_tasks": r["quality"]["effective_tasks"], **weighted(r["quality"], "quality"),
             "list_cost_usd": r["cost_usd"], "cost_share_of_reference": r["cost_share_of_reference"],
             **weighted(r["cut_off"], "cut_off"), **weighted(r["refused"], "refused"),
             **weighted(r["unreadable"], "unreadable")}
            for r in read("evaluation")["single_arms"] if r["option"] in E.CLAUDE5]


def seven_arms() -> list[dict]:
    return [{"workload": r["workload"], "arm": r["arm"], "tasks": r["quality"]["tasks"],
             "effective_tasks": r["quality"]["effective_tasks"], **weighted(r["quality"], "quality"),
             **{k: r[k] for k in ("list_cost_usd", "cost_share_of_reference", "billed_cost_usd", "input_tokens",
                                  "output_tokens", "thinking_tokens")},
             **weighted(r["thought"], "thought"), **weighted(r["cut_off"], "cut_off"),
             **weighted(r["refused"], "refused"), **weighted(r["unreadable"], "unreadable")}
            for r in read("effort")["arms"]]


def by_category() -> list[dict]:
    return [{"results_file": name, "category": r["category"], "arm": r["arm"], "tasks": r["tasks"],
             "answers_right": r["quality"]["count"], "quality_share": r["quality"]["share"],
             "quality_low": r["quality"]["low"], "quality_high": r["quality"]["high"], "list_cost_usd": r["cost_usd"]}
            for name in ("effort", "evaluation") for r in read(name)["by_category"]]


def effort_steps() -> list[dict]:
    return [{"kind": kind, "workload": r["workload"], "from_arm": r["from"], "to_arm": r["to"], "tasks": r["tasks"],
             "quality_difference": r["difference"], "tasks_better": r["better"], "tasks_worse": r["worse"],
             "cost_ratio": r["cost_ratio"], "added_cost_usd": r["added_cost_usd"],
             "usd_per_extra_right_answer": r["usd_per_extra_right_answer"]}
            for kind, key in (("step", "steps"), ("against_reference", "against_reference"))
            for r in read("effort")[key]]


@cache
def best_mix() -> tuple[list[dict], list[dict]]:
    """The upper envelope of the single arms and its quality at each budget, as the routing code computes them."""
    corners, budgets = [], []
    for menu, t in tables().items():
        for workload in R.WORKLOADS:
            rows = t.rows(R.of_workload(t.family, workload))
            w = R.weights(rows.family, workload)[:, None]
            points = np.c_[(rows.C * w).mean(0), (rows.Q * w).mean(0)]
            hull, rounded = frontier.upper_envelope(points), np.round(points, 12)
            for place, corner in enumerate(hull, start=1):
                arm = min(name for name, point in zip(t.names, rounded, strict=True) if (point == corner).all())
                corners.append({"menu": menu, "workload": workload, "arm": arm, "point_order": place,
                                "list_cost_usd": float(corner[0]), "quality_share": float(corner[1])})
            for fraction in F.FRACTIONS:
                budget = fraction * points[t.ref, 0]
                budgets.append({"menu": menu, "workload": workload, "budget_share": fraction,
                                "budget_usd": float(budget),
                                "best_mix_quality_share": float(frontier.q_at_cost(hull, budget))})
    return corners, budgets


def arm_pairs() -> list[dict]:
    t, rows = tables()["wide"], []
    for scope in ("all", *R.FAMILY_SIZE):
        keep = np.ones(len(t.family), bool) if scope == "all" else t.family == scope
        right = t.Q[keep] == 1
        for i, first in enumerate(t.names):
            for j in range(i + 1, len(t.names)):
                a, b = right[:, i], right[:, j]
                rows.append({"scope": scope, "first_arm": first, "second_arm": t.names[j], "tasks": int(keep.sum()),
                             "both_right": int((a & b).sum()), "only_first_right": int((a & ~b).sum()),
                             "only_second_right": int((~a & b).sum()), "neither_right": int((~a & ~b).sum())})
    return rows


def two_answers() -> list[dict]:
    pilot = [{"answer_set": "pilot", "family": "mmlu_pro", "arm": r["arm"], "tasks": r["tasks"],
              **share(r["correctness_changed"], "changed"), **share(r["letter_changed"], "letter_changed"),
              "first_quality_share": r["quality_first"], "second_quality_share": r["quality_second"]}
             for r in read("pilot")["noise"]]
    main = [{"answer_set": "main", "family": r["family"], "arm": r["arm"], "tasks": r["tasks"],
             **share(r["changed"], "changed"), "first_quality_share": r["quality_first"],
             "second_quality_share": r["quality_second"]}
            for name in ("evaluation", "effort") for r in read(name)["noise"]]
    return pilot + main


def refused_by_prompt() -> list[dict]:
    return [{"refusal_group": r["group"], "arm": r["arm"], **share(r["refused"], "refused")}
            for r in read("evaluation")["refusals"]]


def refused_in_block_1() -> list[dict]:
    return [{"subset": r["category"], "arm": r["arm"], "refused": r["refused"], "answers": r["of"]}
            for r in read("refusal_check")["block_1_by_category"]]


def retired_arms() -> list[dict]:
    return [{"arm": r["arm"], "run": r["run"], "family": r["family"], "tasks": r["tasks"],
             **share(r["quality"], "quality"), **share(r["quality_when_answered"], "quality_when_answered"),
             **share(r["refused"], "refused"), **share(r["cut_off"], "cut_off"), "list_cost_usd": r["list_cost_usd"]}
            for r in read("evaluation")["retired_arms"]]


def refused_coding_by_thinking() -> list[dict]:
    return [{"arm": r["arm"], **share(r["without_thinking"], "without_thinking"),
             **share(r["with_thinking"], "with_thinking")} for r in read("evaluation")["refused_without_thinking"]]


def new_arms_by_run() -> list[dict]:
    return [{k: r[k] for k in ("arm", "run", "family", "answers", "refused", "cut_off")}
            for r in read("effort")["refusals"]]


def spend_by_run() -> list[dict]:
    keys = ("run", "requests", "projected_before_usd", "projected_when_sent_usd", "billed_usd")
    return [{"gate": gate, **{k: r[k] for k in keys}} for gate, name in GATES for r in read(name)["spend"]["runs"]]


def spend_by_gate() -> list[dict]:
    return [{"gate": gate, **read(name)["spend"]["total"], "cap_usd": read(name)["spend"]["cap_usd"]}
            for gate, name in GATES]


def ledger_totals() -> list[dict]:
    return [{"gate": gate, "requests": read(name)["spend"]["total"]["requests"],
             "billed_usd": read(name)["spend"]["total"]["billed_usd"]} for gate, name in GATES]


def plan_totals() -> list[dict]:
    return [{"menu": menu, "budget_share": fraction, "quality_in_sample_share": float(found["delivered"]),
             "list_cost_in_sample_usd": float(found["delivered_cost"])}
            for (menu, fraction), (_, found) in plans().items()]


def plan_shares() -> list[dict]:
    rows = []
    for (menu, fraction), (t, found) in plans().items():
        for category in dict.fromkeys(t.category.tolist()):
            x = found["x"][t.category == category][0]
            used = sorted(((float(s), arm) for arm, s in zip(t.names, x, strict=True) if s > P.SMALLEST),
                          key=lambda pair: (-pair[0], pair[1]))
            second = used[1] if len(used) > 1 else (None, None)
            rows.append({"menu": menu, "budget_share": fraction, "category": category, "arms_used": len(used),
                         "main_arm": used[0][1], "main_arm_share": used[0][0], "second_arm": second[1],
                         "second_arm_share": second[0]})
    return rows


def pilot_arms() -> list[dict]:
    return [{"arm": r["arm"], "family": r["family"], "difficulty": r["difficulty"], "run": r["run"], **arm_row(r)}
            for r in read("pilot")["results"]]


def pilot_same_tasks() -> list[dict]:
    return [{"arm": r["arm"], "family": r["family"], **arm_row(r)}
            for r in read("pilot")["same_tasks_as_extra_arm"]["results"]]


def calibration() -> list[dict]:
    return [{"arm": r["arm"], "family": r["family"], **arm_row(r)}
            for name in ("evaluation", "effort") for r in read(name)["calibration"]]


def both_prompts() -> list[dict]:
    keys = ("answers", "quality", "list_cost_usd", "input_tokens", "thinking_tokens", "visible_tokens", "refused",
            "cut_off")
    return [{"arm": r["arm"], "prompt": prompt, **{k: r[prompt][k] for k in keys},
             **share(r[prompt]["thought"], "thought")}
            for r in read("evaluation")["prompts"] for prompt in ("bank", "answer_only")]


def both_prompts_paired() -> list[dict]:
    return [{"arm": r["arm"], "tasks": r["tasks"], **{k: r["quality"][k] for k in (
        "difference", "low", "high", "better", "worse")}, "cost_ratio": r["cost_ratio"]}
            for r in read("evaluation")["prompts"]]


def more_effort() -> list[dict]:
    return [{"family": r["family"], "from_arm": r["from"], "to_arm": r["to"], **{k: r["quality"][k] for k in (
        "tasks", "difference", "low", "high", "better", "worse")}, "cost_ratio": r["cost_ratio"],
             **{k: v for name in ("from_thought", "from_cut_off", "to_thought", "to_cut_off")
                for k, v in share(r[name], name).items()}}
            for r in read("evaluation")["effort"]]


def token_limit() -> list[dict]:
    return [dict(r) for r in read("evaluation")["token_limit"]]


def bank_models_pilot() -> list[dict]:
    return [{"model_id": r["model_id"], "family": r["family"], "difficulty": r["difficulty"], "tasks": r["tasks"],
             **share(r["quality"], "quality"), **mean(r["cost_usd"], "cost_usd"),
             **mean(r["output_tokens"], "output_tokens")} for r in read("pilot")["bank"]]


def bank_models_evaluation() -> list[dict]:
    return [{"workload": r["workload"], "model_id": r["option"], "tasks": r["quality"]["tasks"],
             "effective_tasks": r["quality"]["effective_tasks"], **weighted(r["quality"], "quality"),
             "cost_usd": r["cost_usd"], "cost_share_of_reference": r["cost_share_of_reference"]}
            for r in read("evaluation")["single_arms"] if r["option"] not in E.CLAUDE5]


def graders_on_the_bank() -> list[dict]:
    rows = []
    for family, found in read("grader_parity")["gate_2b"].items():
        rows.append({"family": family, "split": "all", "tasks": found["tasks"], "cells": found["cells"],
                     "cut_off_cells": found["cut_off"]["cells"],
                     "cut_off_scored_1_by_the_bank": found["cut_off"]["bank_scores_1"],
                     "agree_with_the_cut_off_rule": found["with_the_cut_off_rule"]["agree"],
                     "agreement_with_the_cut_off_rule": found["with_the_cut_off_rule"]["agreement"]})
        rows += [{"family": family, "split": split, "cells": part["cells"]}
                 for split, part in found["per_split"].items()]
    return rows


def multiple_choice_graded() -> list[dict]:
    found = read("grader_parity")["mmlu_pro"]  # Gate 2A's entry, on the same tasks as Gate 2B's
    return [{"family": "mmlu_pro", "tasks": found["tasks"], "cells": found["cells"]}]


def judge() -> list[dict]:
    return [{"grader_verdict": grader, "judge_verdict": verdict, "answers": n}
            for grader, row in read("judge_check")["confusion"].items() for verdict, n in row.items() if n]


def public_tests() -> list[dict]:
    """The same count that the numbers page makes on the file, in pandas."""
    t = pd.read_csv(LIVE_RESULTS / "public_tests.csv")
    return [{"arm": arm, "run": run, "answers": len(g), "were_run": int(g["ran"].sum()),
             "passed_every_public_test": int(g["all_passed"].sum()), "hit_the_time_limit": int(g["timed_out"].sum()),
             "passed_share_mean": float(g["share_passed"].mean())} for (arm, run), g in t.groupby(["arm", "run"])]


def shared_mistakes() -> list[dict]:
    found = read("pilot")["shared_misses"]
    crowd = found["crowd_against_the_key"]
    return ([{"what": "missed by the best arm", "part": found["arm"], "n": found["missed"]}]
            + [{"what": "same wrong letter", "part": arm, "n": n} for arm, n in found["same_letter"].items()]
            + [{"what": "crowd against the key", "part": "tasks", "n": crowd["tasks"]},
               {"what": "crowd against the key", "part": "with the best arm", "n": crowd["with_the_best_arm"]}]
            + [{"what": "bank models right", "part": t["task_id"], "n": t["bank_models_right"]}
               for t in found["tasks"]])


def probe_asked_twice() -> list[dict]:
    keys = ("family", "answers", "tasks", "share_of_tasks", "first_right", "second_right")
    return [{k: r[k] for k in keys} for r in read("escalation")["asked_twice"]]


def probe_asked_twice_by_arm() -> list[dict]:
    return [{"family": r["family"], "answers": r["answers"], "arm": arm, "right_share": right}
            for r in read("escalation")["asked_twice"] for arm, right in r["arms_right"].items()]


@dataclass(frozen=True)
class Part:
    query: str  # the file in warehouse/analyses/parity, without .sql
    keys: tuple[str, ...]  # what one row is
    expected: Callable[[], list[dict]]


@dataclass(frozen=True)
class Check:
    id: str
    what: str
    equals: str
    parts: tuple[Part, ...]


ARM = ("arm", "family")
CHECKS = (
    Check("P01", "Rows of the answers fact per file and run", "the row counts of the three score files",
          (Part("p01_answers_per_file_and_run", ("source_file", "run"), answers_per_file),)),
    Check("P02", "Tasks, arms and runs", "the task list and the config",
          (Part("p02_tasks_arms_and_runs", ("what", "part"), dimensions),)),
    Check("P03", "Arm summary, five arms", "live/evaluation single_arms",
          (Part("p03_five_arms", ("workload", "arm"), five_arms),)),
    Check("P04", "Arm summary, seven arms", "live/effort arms",
          (Part("p04_seven_arms", ("workload", "arm"), seven_arms),)),
    Check("P05", "Arm by category", "live/effort and live/evaluation by_category",
          (Part("p05_arm_by_category", ("results_file", "category", "arm"), by_category),)),
    Check("P06", "Effort steps", "live/effort steps and against_reference, without the bootstrap interval",
          (Part("p06_effort_steps", ("kind", "workload", "from_arm", "to_arm"), effort_steps),)),
    Check("P07", "The best mix", "the routing code's upper envelope and its quality at five budgets, on all tasks",
          (Part("p07a_best_mix_points", ("menu", "workload", "arm"), lambda: best_mix()[0]),
           Part("p07b_best_mix_budgets", ("menu", "workload", "budget_share"), lambda: best_mix()[1]))),
    Check("P08", "Arm pairs", "a count in Python on the same table",
          (Part("p08_arm_pairs", ("scope", "first_arm", "second_arm"), arm_pairs),)),
    Check("P09", "Two answers", "noise of live/pilot, live/evaluation and live/effort",
          (Part("p09_two_answers", ("answer_set", "family", "arm"), two_answers),)),
    Check("P10", "Refusals",
          "live/evaluation refusals, retired_arms, refused_without_thinking, live/refusal_check "
          "block_1_by_category, live/effort refusals",
          (Part("p10a_refused_by_prompt", ("refusal_group", "arm"), refused_by_prompt),
           Part("p10b_refused_in_block_1", ("subset", "arm"), refused_in_block_1),
           Part("p10c_retired_arms", ("arm", "run", "family"), retired_arms),
           Part("p10d_refused_coding_by_thinking", ("arm",), refused_coding_by_thinking),
           Part("p10e_new_arms_by_run", ("arm", "run", "family"), new_arms_by_run))),
    Check("P11", "Spend", "spend of live/pilot, live/evaluation and live/effort, and the three ledger totals",
          (Part("p11a_spend_by_run", ("gate", "run"), spend_by_run),
           Part("p11b_spend_by_gate", ("gate",), spend_by_gate),
           Part("p11c_ledger_totals", ("gate",), ledger_totals))),
    Check("P12", "The plan in use", "analysis.plan on all tasks: quality, cost and shares, in sample",
          (Part("p12a_plan_totals", ("menu", "budget_share"), plan_totals),
           Part("p12b_plan_shares", ("menu", "budget_share", "category"), plan_shares))),
    Check("P13", "The pilot's arms", "live/pilot results and same_tasks_as_extra_arm: counts, shares and means",
          (Part("p13a_pilot_arms", ("arm", "family", "difficulty"), pilot_arms),
           Part("p13b_pilot_same_tasks", ARM, pilot_same_tasks))),
    Check("P14", "Calibration tasks", "calibration of live/evaluation and live/effort: counts, shares and means",
          (Part("p14_calibration", ARM, calibration),)),
    Check("P15", "Both prompts", "live/evaluation prompts",
          (Part("p15a_both_prompts", ("arm", "prompt"), both_prompts),
           Part("p15b_both_prompts_paired", ("arm",), both_prompts_paired))),
    Check("P16", "More effort, Gate 2B", "live/evaluation effort",
          (Part("p16_more_effort_gate_2b", ("family", "from_arm", "to_arm"), more_effort),)),
    Check("P17", "The token limit", "live/evaluation token_limit",
          (Part("p17_token_limit", ARM, token_limit),)),
    Check("P18", "The bank's models", "live/pilot bank, and the bank's rows of live/evaluation single_arms",
          (Part("p18a_bank_models_pilot", ("model_id", "family", "difficulty"), bank_models_pilot),
           Part("p18b_bank_models_evaluation", ("workload", "model_id"), bank_models_evaluation))),
    Check("P19", "Our graders against the bank's",
          "live/grader_parity: answers graded, cut-off answers, and the same score with the cut-off rule",
          (Part("p19a_graders_on_the_bank", ("family", "split"), graders_on_the_bank),
           Part("p19b_multiple_choice_graded", ("family",), multiple_choice_graded))),
    Check("P20", "The judge", "live/judge_check confusion", (Part("p20_judge", ("grader_verdict", "judge_verdict"),
                                                                   judge),)),
    Check("P21", "The public tests", "the same count in Python on the file",
          (Part("p21_public_tests", ("arm", "run"), public_tests),)),
    Check("P22", "Shared mistakes", "live/pilot shared_misses",
          (Part("p22_shared_mistakes", ("what", "part"), shared_mistakes),)),
    Check("P23", "The probe asked twice", "live/escalation asked_twice",
          (Part("p23a_probe_asked_twice", ("family", "answers"), probe_asked_twice),
           Part("p23b_probe_asked_twice_by_arm", ("family", "answers", "arm"), probe_asked_twice_by_arm))),
)


# The comparison


def plain(value):
    """A value of a query or of a results file as a Python value. Not-a-number is nothing."""
    if isinstance(value, Decimal | np.floating):
        value = float(value)
    if isinstance(value, np.integer):
        value = int(value)
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def key_of(row: dict, keys: tuple[str, ...]) -> tuple:
    """A row's key. A number in a key is rounded, so 0.1 is the same key in a file and in an engine."""
    return tuple(round(v, 9) if isinstance(v := plain(row[k]), float) else v for k in keys)


def difference(got, want) -> float:
    """0 if equal, the relative difference of two numbers, and infinity for anything else that differs."""
    got, want = plain(got), plain(want)
    if got is None or want is None or isinstance(want, str | bool):
        return 0.0 if got == want else math.inf
    if isinstance(want, int) and not float(got).is_integer():
        return math.inf  # a count is a whole number
    if got == want or (isinstance(want, float) and 0 in (got, want) and abs(got - want) <= ROUNDING_OF_ZERO):
        return 0.0
    return abs(got - want) / max(abs(got), abs(want)) if isinstance(want, float) else math.inf


def compare(actual: list[dict], expected: list[dict], keys: tuple[str, ...]) -> dict:
    """Rows by key, then every column that the report has. Says what differs, in words."""
    got, want = ({key_of(r, keys): r for r in rows} for rows in (actual, expected))
    problems = []
    if len(got) != len(actual) or len(want) != len(expected):
        problems.append("a key is there twice")
    problems += [f"only in the warehouse: {k}" for k in sorted(set(got) - set(want), key=str)[:5]]
    problems += [f"only in the report: {k}" for k in sorted(set(want) - set(got), key=str)[:5]]
    values, worst = 0, 0.0
    for key in want.keys() & got.keys():
        for column, value in want[key].items():
            if column in keys:
                continue
            if column not in got[key]:
                problems.append(f"the query has no column {column}")
                continue
            values += 1
            off = difference(got[key][column], value)
            if off > TOLERANCE:
                problems.append(f"{key} {column}: the warehouse has {plain(got[key][column])!r}, "
                                f"the report has {plain(value)!r}")
            elif off > worst:
                worst = off
    return {"rows": len(want), "values": values, "largest_relative_difference": worst, "problems": problems[:20]}


def rows_of(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    cursor = con.execute(sql)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def run(database: Path = DATABASE, compiled: Path | None = None) -> list[dict]:
    """Every check on one built warehouse. `compiled` is where `dbt compile` wrote the analyses."""
    folder = (compiled or D.compiled()) / "parity"
    out = []
    with duckdb.connect(str(database), read_only=True) as con:
        for check in CHECKS:
            parts = [compare(rows_of(con, (folder / f"{p.query}.sql").read_text()), p.expected(), p.keys) | {
                "query": p.query} for p in check.parts]
            out.append({
                "check": check.id, "what": check.what, "must_equal": check.equals,
                "queries": [p["query"] for p in parts], "rows": sum(p["rows"] for p in parts),
                "values": sum(p["values"] for p in parts),
                "largest_relative_difference": max(p["largest_relative_difference"] for p in parts),
                "passed": not any(p["problems"] for p in parts),
                "problems": [f"{p['query']}: {text}" for p in parts for text in p["problems"]],
            })
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="also write results/warehouse/parity.json")
    args = parser.parse_args()
    D.dbt("compile")
    found = run()
    for row in found:
        print(f"{row['check']}  {'ok  ' if row['passed'] else 'FAIL'}  {row['rows']:>4} rows  {row['values']:>5} "
              f"values  largest difference {row['largest_relative_difference']:.1e}  {row['what']}")
        for problem in row["problems"]:
            print(f"      {problem}")
    print(f"{sum(r['passed'] for r in found)} of {len(found)} checks pass, on {sum(r['values'] for r in found):,} "
          f"values of {sum(r['rows'] for r in found):,} rows")
    if args.write:
        results.Run(__file__).write("warehouse/parity", {
            "tolerance": TOLERANCE, "rounding_of_zero": ROUNDING_OF_ZERO, "checks": found,
            "passed": sum(r["passed"] for r in found), "of": len(found),
            "rows": sum(r["rows"] for r in found), "values": sum(r["values"] for r in found),
            "largest_relative_difference": max(r["largest_relative_difference"] for r in found)})
    if not all(r["passed"] for r in found):
        raise SystemExit("a mart disagrees with a report. Find the cause. Tune neither.")


if __name__ == "__main__":
    main()
