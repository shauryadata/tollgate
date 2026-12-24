"""Gate 2B's analysis: results/live/evaluation.json and results/live/routing.json.

Reads only what is in git: the score tables of both gates, the bank's answers under our graders, the flags, and the
manifest. docs/live/ANALYSIS-PLAN-2B.md says what is computed and why. It was committed before the first evaluation
request, and its amendment of Dec 23 before the first request with the new prompt.
"""

import json
from pathlib import Path

import pandas as pd

from tollgate import results
from tollgate.live import analysis as A
from tollgate.live import evaluation as E
from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.report import arm_row, spend_summary
from tollgate.live.routing import RESAMPLE_SPLITS, WORKLOADS, Question
from tollgate.results import Run

BANK_AT = 0.5  # Gate 1 gives the bank's gain at half the reference's cost
SIZES = (1500, 4000)  # MMLU-Pro tasks: as first planned, and as bought


def load(folder: Path = LIVE_RESULTS) -> dict:
    answers, bank = E.load_answers(folder), pd.read_csv(folder / "bank_scores.csv")
    limit = folder / "eval_token_limit.csv"
    return {"answers": answers, "scores": E.load_scores(folder), "bank": bank,
            "again": pd.read_csv(limit) if limit.exists() else None,
            "spend": pd.read_csv(folder / "eval_spend.csv"), "plans": pd.read_csv(folder / "eval_plans.csv")}


def evaluation(data: dict, cap: float) -> dict:
    """Everything about the arms one at a time."""
    answers = data["answers"]
    t, kept, left_out = E.table(answers, data["bank"], "eval")
    first = answers[(answers["split"] == "eval") & (answers["sample_index"] == 0)]
    planned = first.groupby("family")["task_id"].nunique().to_dict()
    return {
        "tasks": {"asked": planned, "in_every_table": kept.groupby("family").size().to_dict(), "left_out": left_out},
        "single_arms": E.single_arms(t, kept, answers), "effort": E.effort_steps(t, kept, answers),
        "noise": E.noise(answers), "by_category": E.by_category(t),
        "token_limit": None if data["again"] is None else E.token_limit(first, data["again"], planned),
        "calibration": calibration(answers), "spend": spend_summary(data["spend"], data["plans"], cap),
        "price_of_the_rest": E.price_of_the_rest(data["spend"], planned["mmlu_pro"]),
        "refusals": E.refusals(data["scores"]), "prompts": E.prompts_compared(data["scores"]),
        "retired_arms": E.retired_arms(data["scores"]),
        "refused_without_thinking": E.refused_without_thinking(data["scores"]),
    }


def calibration(answers: pd.DataFrame) -> list[dict]:
    """The five arms on the 216 calibration tasks: MMLU-Pro with the new prompt, coding as it always was."""
    first = answers[(answers["split"] == "cal") & (answers["sample_index"] == 0)]
    return [{"arm": arm, "family": family, **arm_row(first[(first["arm"] == arm) & (first["family"] == family)])}
            for arm in E.CLAUDE5 for family in ("mmlu_pro", "livecodebench")]


def sentence(gain: dict, interval: dict) -> str:
    """The answer to the gate's question. It follows from the headline and its interval and from nothing else."""
    points = f"{100 * gain['mean']:.1f} points [{100 * interval['low']:.1f}, {100 * interval['high']:.1f}]"
    where = "on held-out tasks, at 25% of the cost of `opus-xhigh`"
    if interval["low"] > 0:
        return f"Yes. The category router beats the best mix of single Claude arms by {points} {where}."
    if interval["high"] < 0:
        return f"No. The category router does worse than the best mix of single Claude arms, by {points}, {where}."
    return (f"The data does not show a gain. The category router and the best mix of single Claude arms differ by "
            f"{points} {where}, and the interval includes zero.")


def routing(data: dict, resamples: int = A.RESAMPLES, workers: int = 5) -> dict:
    answers, bank = data["answers"], data["bank"]
    options = {"resamples": resamples, "workers": workers}
    ev, kept, _ = E.table(answers, bank, "eval")
    cal, _, _ = E.table(answers, bank, "cal")
    found = A.frontiers(cal, ev, **options)
    cell = {(r["workload"], r["menu"], r["protocol"], r["router"], r["budget"]): r for r in found["rows"]}
    top = [cell["pooled", "claude5", "60_splits", "category", b] for b in (A.FIRST, A.SECOND)]
    curse, picks = A.planned_and_delivered(cal, ev)

    by_text, from_answers = E.load_flags()
    without = {"without_flagged_tasks": by_text, "without_flagged_tasks_or_the_two_found_from_answers":
               by_text | from_answers}
    sensitivity = []
    for name, dropped in without.items():
        parts = {s: E.table(answers, bank, s, without=dropped)[0] for s in ("cal", "eval")}
        pooled = {"variant": name, "menu": "claude5", "workload": "pooled"}
        sensitivity += [{**pooled, "protocol": "60_splits", **r} for r in A.headline_of(parts["eval"], **options)]
        sensitivity += [{**pooled, "protocol": "cold_start", **r}
                        for r in A.cold_headline(parts["cal"], parts["eval"], **options)]
    theirs = {s: E.table(answers, bank, s, grade="quality_bank")[0] for s in ("cal", "eval")}
    for menu in ("bank5", "all10"):
        q = Question(menu, "category", E.workloads(menu)[0])
        sensitivity += [{"variant": "the_banks_own_scores", "menu": menu, "workload": q.workload,
                         "protocol": "60_splits", **r} for r in A.headline_of(theirs["eval"], q, **options)]
    # On the pooled workload the shuffled labels still tell the families apart. With one family they tell nothing.
    sensitivity += [{"variant": "shuffled_categories", "menu": "claude5", "workload": w, "protocol": "60_splits", **r}
                    for w in WORKLOADS for r in A.shuffled_control(ev, Question("claude5", "category", w))]

    first, second, counts = E.two_answers(answers, bank)
    gate_1 = json.loads((results.RESULTS / "bank.json").read_text())["sixty_splits"]
    bank_check = [{"router": r, "budget": BANK_AT, "here": cell["pooled", "bank5", "60_splits", r, BANK_AT],
                   "gate_1": gate_1[r]["gain_over_single_mix_at_50pct"]} for r in ("family", "category")]
    return {
        "headline": {"menu": "claude5", "router": "category", "workload": "pooled", "protocol": "60_splits",
                     "at_25pct": top[0], "at_50pct": top[1],
                     "answer": sentence(top[0]["gain_spread"], top[0]["gain_interval"])},
        "resamples": resamples, "splits_per_resample": RESAMPLE_SPLITS,
        "largest_path_difference": found["largest_path_difference"], "frontiers": found["rows"],
        "curves": found["curves"], "more_arms": A.menu_gain(found), "learning_curve": A.learning_curve(ev, **options),
        "precision": A.precision(ev, kept["order"].to_numpy(), SIZES, **options),
        "optimizers_curse": curse, "picks": picks, "shadow_prices": A.shadow_prices(ev), "sensitivity": sensitivity,
        "bank_check": bank_check,
        "two_samples": {"tasks": counts, "rows": A.two_samples(first, second, **options)},
    }


def main() -> None:
    run = Run(__file__, seeds={"splits": "0..59", "bootstrap": A.SEED})
    data, config = load(), load_config()
    run.write("live/evaluation", evaluation(data, config.cap("2B")))
    found = routing(data)
    run.write("live/routing", {**found, "arms": {a: config.arms[a].model for a in E.CLAUDE5}})
    print(found["headline"]["answer"])


if __name__ == "__main__":
    main()
