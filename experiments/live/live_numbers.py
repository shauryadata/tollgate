"""Write docs/live/NUMBERS.md from the files in results/live, and the generated tables in the gate report.

Nothing here computes a result. Every table says which file and key its values come from, so the page
cannot drift from the results. tests/test_live_results.py fails if a committed page is out of date.
"""

import math
import re

from tollgate import results
from tollgate.paths import ROOT

OUT = ROOT / "docs" / "live" / "NUMBERS.md"
REPORT = ROOT / "docs" / "gates" / "GATE-2A-REPORT.md"
ALL = "difficulty=all"


def pct(v, d=1):
    return f"{100 * v:.{d}f}%"


def pct2(v):
    return pct(v, 2)


def with_interval(v):
    return f"{pct(v['share'])} [{pct(v['low'])}, {pct(v['high'])}]"


def rate(v):
    return f"{pct(v['share'])} ({v['count']} of {v['of']})"


def usd(v):
    if not v:
        return "$0"
    return f"${v:,.{max(2 - math.floor(math.log10(abs(v))), 0)}f}"


def cents(v):
    return f"${v:,.2f}"


def exact_usd(v):
    return f"${v:.4f}"


def integer(v):
    return f"{v:,.0f}"


def seconds(v):
    return f"{v:.1f} s"


def yes(v):
    return "yes" if v else "no"


def text(v):
    return str(v)


def value(file: str, key: str, fmt) -> str:
    try:
        found = results.lookup(file, key)
    except KeyError:
        return "not measured"
    return "not measured" if found is None else fmt(found)


def grid(columns: list[str], rows: list[tuple], corner: str = "") -> list[str]:
    """One row per quantity, one column per arm or model. `<id>` in the key stands for the column's name."""
    out = [f"| {corner} | " + " | ".join(columns) + " | Source |", "|---" * (len(columns) + 2) + "|"]
    for label, file, key, fmt in rows:
        cells = [value(file, key.replace("<id>", c), fmt) for c in columns]
        out.append(f"| {label} | " + " | ".join(cells) + f" | `{file}` `{key}` |")
    return out


def listing(rows: list[tuple]) -> list[str]:
    out = ["| Number | Value | Source |", "|---|---|---|"]
    return out + [f"| {label} | {value(file, key, fmt)} | `{file}` `{key}` |" for label, file, key, fmt in rows]


PILOT, PLAN, PARITY, BOX = "live/pilot", "live/plan", "live/grader_parity", "live/sandbox_check"
DISPUTED, JUDGE = "live/disputed_tasks", "live/judge_check"


SAME_TASKS = "Every arm on only the tasks that `{}` answered"


def arms() -> list[str]:
    return [a["arm"] for a in results.read(PILOT)["arms"]]


def per_arm(family: str) -> list[tuple]:
    at = f"results[arm=<id>,family={family},{ALL}]"
    rows = [("Tasks", "tasks", integer), ("Quality, 95% interval", "quality", with_interval),
            ("Input tokens, mean", "input_tokens/mean", integer)]
    if family == "livecodebench":
        rows[2:2] = [(f"Quality, {d}", f"@{d}/quality", with_interval) for d in ("easy", "medium", "hard")]
    for kind, name in (("output", "Output tokens"), ("thinking", "Thinking tokens")):
        rows += [(f"{name}, {label}", f"{kind}_tokens/{stat}", integer) for stat, label in
                 (("mean", "mean"), ("median", "median"), ("p95", "95th percentile"), ("max", "largest"))]
    rows += [("Answers with any thinking", "thought", rate), ("List cost per task, mean", "list_cost_usd/mean", usd),
             ("Billed cost per task, mean", "billed_cost_usd/mean", usd),
             ("Cut off by `max_tokens`", "truncated", rate), ("Refused", "refused", rate),
             ("No answer could be read", "unparsed", rate), ("Failed API requests", "api_errors", rate)]
    full = []
    for label, key, fmt in rows:
        level = re.match(r"@(\w+)/", key)
        place = at.replace(ALL, f"difficulty={level.group(1)}") if level else at
        full.append((label, PILOT, f"{place}/{key[level.end():] if level else key}", fmt))
    return full


def pilot_tables() -> list[tuple[str, list[str]]]:
    p, names = results.read(PILOT), arms()
    families = list(dict.fromkeys(r["family"] for r in p["results"]))
    title = {"mmlu_pro": "MMLU-Pro", "livecodebench": "LiveCodeBench"}
    out = [(f"Pilot, {title[f]}", grid(names, per_arm(f), "Arm")) for f in families]
    extra = p["same_tasks_as_extra_arm"]
    if extra["results"]:
        at = "same_tasks_as_extra_arm/results[arm=<id>,family={}]/{}"
        rows = [(f"{title[f]}: {label}", PILOT, at.format(f, key), fmt) for f in families for label, key, fmt in
                (("tasks", "tasks", integer), ("quality", "quality", with_interval),
                 ("list cost, mean", "list_cost_usd/mean", usd),
                 ("output tokens, mean", "output_tokens/mean", integer),
                 ("thinking tokens, mean", "thinking_tokens/mean", integer),
                 ("answers with any thinking", "thought", rate))]
        out.append((SAME_TASKS.format(extra["extra_arm"]), grid(names, rows, "Arm")))
    noisy = [n["arm"] for n in p["noise"]]
    if noisy:
        at = "noise[arm=<id>]/{}"
        out.append(("Run-to-run noise: the same MMLU-Pro tasks asked twice", grid(noisy, [
            ("Tasks asked twice", PILOT, at.format("tasks"), integer),
            ("Correctness changed", PILOT, at.format("correctness_changed"), with_interval),
            ("Chosen letter changed", PILOT, at.format("letter_changed"), with_interval),
            ("Quality, first time", PILOT, at.format("quality_first"), pct),
            ("Quality, second time", PILOT, at.format("quality_second"), pct)], "Arm")))
    timed = list(dict.fromkeys(x["arm"] for x in p["latency"]["results"]))
    if timed:
        at = "latency/results[arm=<id>,family={}]/{}"
        rows = [(f"{title[f]}: {label}", PILOT, at.format(f, key), fmt) for f in families for label, key, fmt in
                (("requests", "requests", integer),
                 ("first visible text, median", "first_text_seconds/median", seconds),
                 ("first visible text, 95th percentile", "first_text_seconds/p95", seconds),
                 ("whole answer, median", "total_seconds/median", seconds),
                 ("whole answer, 95th percentile", "total_seconds/p95", seconds),
                 ("output tokens per second, median", "output_tokens_per_second/median", integer))]
        out.append(("Latency", grid(timed, rows, "Arm")))
    models = list(dict.fromkeys(b["model_id"] for b in p["bank"]))
    at = "bank[model_id=<id>,family={}," + ALL + "]/{}"
    rows = [(f"{title[f]}: {label}", PILOT, at.format(f, key), fmt) for f in families for label, key, fmt in
            (("tasks", "tasks", integer), ("quality", "quality", with_interval),
             ("cost per task, mean", "cost_usd/mean", usd), ("output tokens, mean", "output_tokens/mean", integer))]
    out.append(("The bank's five models on the same tasks", grid(models, rows, "Model")))
    return out


def misses_table() -> list[str]:
    """On the tasks the best arm got wrong: who picked the very same wrong letter?"""
    found = results.read(PILOT)["shared_misses"]
    crowd, at = found["crowd_against_the_key"], "shared_misses/crowd_against_the_key"
    return listing([(f"Multiple-choice tasks that `{found['arm']}` missed", PILOT, "shared_misses/missed", integer),
                    *[(f"Of those, `{arm}` chose the same wrong letter on", PILOT, f"shared_misses/same_letter/{arm}",
                       integer) for arm in found["same_letter"]],
                    (f"Tasks where {crowd['arms_at_least']} or more arms agree on one wrong letter", PILOT,
                     f"{at}/tasks", integer),
                    (f"Of those, `{found['arm']}` is one of them on", PILOT, f"{at}/with_the_best_arm", integer)])


def disputed_tables() -> list[str]:
    """Tasks where the benchmark itself is wrong."""
    found = results.read(DISPUTED)
    keys, code = found["answer_keys"], found["refused_outputs"]
    return [
        *listing([(f"`{k['task_id']}`: option {label}", DISPUTED, f"answer_keys[task_id={k['task_id']}]/{part}", text)
                  for k in keys
                  for part, label in (("letter_by_formula", "that the formula gives"), ("letter_in_key", "in the key"))
                  ]), "",
        *listing([
            ("Coding tasks that no model passed", DISPUTED, "passed_by_no_model/tasks", lambda v: str(len(v))),
            ("Coding tasks that at least one model passed", DISPUTED, "passed_by_no_model/others", integer),
            *[(f"Coding tasks that `{arm}` passed", DISPUTED, f"passed_by_no_model/passed_by_arm/{arm}", integer)
              for arm in found["passed_by_no_model"]["passed_by_arm"]],
            (f"Coding tasks with a malformed test, of all {found['coding_tests']['tasks']} in the manifest", DISPUTED,
             "coding_tests/malformed", lambda v: str(len(v))),
            *[(f"`{r['task_id']}`: answers refused over a valid output, of {r['answers']}", DISPUTED,
               f"refused_outputs[task_id={r['task_id']}]/valid", integer) for r in code],
            *[(f"Statements that say any valid answer will do, {name}", DISPUTED, f"says_any_answer_will_do/{s}",
               lambda v: str(len(v))) for s, name in (("cal", "calibration"), ("eval", "evaluation candidates"))],
        ])]


def judge_confusion() -> list[str]:
    counts = results.read(JUDGE)["confusion"]
    out = ["| What the grader found | Judge: it matches | Judge: it does not | No verdict |", "|---|---|---|---|"]
    return out + [f"| {label} | " + " | ".join(integer(counts[key][v]) for v in ("match", "no_match", "no_verdict"))
                  + " |" for key, label in (("right", "the right letter"), ("wrong", "a wrong letter"),
                                            ("no_letter", "no letter"))]


def judge_table() -> list[str]:
    pool = results.read(JUDGE)["pool"]["answers"]
    return listing([
        ("Answers judged", JUDGE, "answers", integer),
        ("Agreement with the grader", JUDGE, "agreement", with_interval),
        ("Cohen's kappa", JUDGE, "kappa", lambda v: f"{v['value']:.3f} [{v['low']:.3f}, {v['high']:.3f}]"),
        ("Agreement where the grader gave 1", JUDGE, "agreement_on/scored_1", with_interval),
        ("Agreement where the grader gave 0", JUDGE, "agreement_on/scored_0", with_interval),
        (f"Agreement, weighted to all {pool:,} pilot answers", JUDGE, "agreement_weighted_to_the_pool", pct2),
        ("Answers without a letter", JUDGE, "parse_failures/answers", integer),
        ("Of those, scored as correct by the judge", JUDGE, "parse_failures/judge_would_score_correct", integer),
        ("The judge read the same letter as the grader", JUDGE, "same_letter", with_interval),
        ("Verdicts that contradict the letter the judge read", JUDGE, "contradicts_its_letter", integer)])


def recommended_table() -> list[str]:
    at = "recommended"
    return listing([("MMLU-Pro tasks", PLAN, f"{at}/mmlu_pro", integer),
                    ("LiveCodeBench tasks", PLAN, f"{at}/livecodebench", integer),
                    ("Arms", PLAN, f"{at}/arms", integer), ("Projected bill", PLAN, f"{at}/total_usd", cents),
                    *[(f"Of that, `{a}`", PLAN, f"{at}/usd_by_arm/{a}", cents)
                      for a in results.read(PLAN)["recommended"]["usd_by_arm"]]])


def precision_table() -> list[str]:
    title = {"mmlu_pro": "MMLU-Pro", "livecodebench": "LiveCodeBench"}
    return listing([(f"{title[p['family']]}, {int(n):,} tasks", PLAN,
                     f"precision[family={p['family']}]/half_width/{n}", lambda v: f"{100 * v:.1f} points")
                    for p in results.read(PLAN)["precision"] for n in p["half_width"]])


def spend_table() -> list[str]:
    spend = results.read(PILOT)["spend"]
    out = ["| Run | Requests | Projected before the run | Billed |", "|---|---|---|---|"]
    for r in [*spend["runs"], {"run": "total", **spend["total"]}]:
        out.append(f"| {r['run']} | {r['requests']:,} | {exact_usd(r['projected_before_usd'])} | "
                   f"{exact_usd(r['billed_usd'])} |")
    return out


def plan_table() -> list[str]:
    plan = results.read(PLAN)
    budgets = plan["budgets_usd"]
    out = ["| MMLU-Pro | LiveCodeBench | Arms | Projected bill | " + " | ".join(f"Fits ${b}" for b in budgets) + " |",
           "|---" * (4 + len(budgets)) + "|"]
    for p in plan["plans"]:
        arms_text = f"{p['arms']}, with `{plan['extra_arm']}`" if p["with_extra_arm"] else str(p["arms"])
        fits = " | ".join(yes(p["fits"][str(b)]) for b in budgets)
        out.append(f"| {p['mmlu_pro']:,} | {p['livecodebench']} | {arms_text} | {cents(p['total_usd'])} | {fits} |")
    return out


def parity_table() -> list[str]:
    models = list(results.read(PARITY)["mmlu_pro"]["per_model"])
    rows = [("Answers graded", "cells", integer), ("Same score as the bank", "agreement", pct2),
            ("Same, on the calibration tasks alone", "per_split/cal/agreement", pct2),
            *[(m, f"per_model/{m}/agreement", pct2) for m in models],
            *[(d, f"per_difficulty/{d}/agreement", pct2) for d in ("easy", "medium", "hard")]]
    out = ["| | MMLU-Pro | LiveCodeBench |", "|---|---|---|"]
    for label, key, fmt in rows:
        cells = [value(PARITY, f"{f}/{key}", fmt) for f in ("mmlu_pro", "livecodebench")]
        out.append(f"| {label} | " + " | ".join(c.replace("not measured", "") for c in cells) + " |")
    return out


GRADERS = [
    ("Multiple choice: answers graded", PARITY, "mmlu_pro/cells", integer),
    ("Multiple choice: same score as the bank", PARITY, "mmlu_pro/agreement", lambda v: pct(v, 3)),
    ("Multiple choice: ours 1, bank 0", PARITY, "mmlu_pro/counts/ours_1_bank_0", integer),
    ("Multiple choice: ours 0, bank 1", PARITY, "mmlu_pro/counts/ours_0_bank_1", integer),
    ("Coding: answers graded", PARITY, "livecodebench/cells", integer),
    ("Coding: same score as the bank", PARITY, "livecodebench/agreement", lambda v: pct(v, 3)),
    ("Coding: ours 1, bank 0", PARITY, "livecodebench/counts/ours_1_bank_0", integer),
    ("Coding: ours 0, bank 1", PARITY, "livecodebench/counts/ours_0_bank_1", integer),
    ("Coding: answers stopped by the 6-second limit", PARITY, "livecodebench/time_limit/answers", integer),
    ("Coding: time in the evaluator for all of them, one container at a time", PARITY,
     "livecodebench/evaluator_seconds", lambda v: f"{v / 60:.0f} minutes"),
    ("Grading image", PARITY, "livecodebench/image_bytes", lambda v: f"{v / 1e6:.0f} MB"),
    ("Every sandbox check passed", BOX, "all_ok", yes),
    ("Processes a grading container could start before it was refused", BOX,
     "seen_from_inside/processes_before_refusal", integer),
]


def render() -> str:
    out = ["# Numbers of the live runs", "",
           "Generated by `experiments/live/live_numbers.py` from the files in `results/live/`. Do not edit by hand.",
           "`make live-report` rebuilds it, and a test fails if it falls out of date.", "",
           "How to read it:", "",
           "- Source names a file in `results/` (add `.json`) and the key inside it. `<id>` stands for the column's",
           "  arm or model. A part such as `results[arm=haiku-off,family=mmlu_pro]` picks the entry with those fields.",
           "- An interval in brackets is a Wilson 95% interval.",
           "- List cost is tokens times the standard price. It is what a live request costs, and what the optimizer",
           "  uses. Billed cost is what was paid. A batch is billed at half of the list price.", "",
           "## Graders", "", *listing(GRADERS), ""]
    if (ROOT / "results" / f"{PILOT}.json").exists():
        p = results.read(PILOT)
        for title, lines in pilot_tables():
            out += [f"## {title}", "", *lines, ""]
            if title.startswith("Run-to-run") and p["shared_misses"]:
                out += ["## Mistakes that the arms share", "", *misses_table(), "",
                        "## Tasks where the benchmark is wrong", "", *disputed_tables(), ""]
            if title.startswith("The bank"):
                out += [f"- {c}" for c in p["caveats"]] + [""]
            if title == "Latency":
                out += [f"First request {p['latency']['first_request_utc']}, last {p['latency']['last_request_utc']}. "
                        + p["latency"]["note"], ""]
        if (ROOT / "results" / f"{JUDGE}.json").exists():
            out += ["## The judge check", "", *judge_confusion(), "", f"Source: `{JUDGE}` `confusion`.", "",
                    *judge_table(), "", "The interval of kappa comes from resampling the questions.", ""]
        out += ["## Spend", "", *spend_table(), "", f"Source: `{PILOT}` `spend`. The cap was "
                f"{cents(p['spend']['cap_usd'])}.", ""]
    if (ROOT / "results" / f"{PLAN}.json").exists():
        plan = results.read(PLAN)
        out += ["## Projected bill of Part B", "", *plan_table(), "",
                f"Source: `{PLAN}` `plans`. Every figure is the pilot's mean billed cost per request times "
                f"{plan['safety_factor']}, with a repeat on {pct(plan['repeat_share'], 0)} of the tasks and a latency "
                "probe the size of P4.", "",
                "## How precisely each sample size separates two arms", "", *precision_table(), "",
                "Half the width of a 95% interval for the difference in quality between the two arms that disagreed "
                "most in the pilot.", "",
                "## Recommended plan for Part B", "", *recommended_table(), "", plan["recommended"]["reason"], ""]
    return "\n".join(out)


def fill(report: str, name: str, body: list[str]) -> str:
    """Replace what sits between the report's <!-- name start --> and <!-- name end --> markers."""
    block = re.compile(rf"(<!-- {name} start -->).*?(<!-- {name} end -->)", re.S)
    if not block.search(report):
        raise ValueError(f"the report has no markers for {name}")
    return block.sub(lambda m: f"{m.group(1)}\n" + "\n".join(body) + f"\n{m.group(2)}", report)


def without_source(lines: list[str]) -> list[str]:
    return [line.rsplit(" | ", 1)[0] + " |" if i != 1 else line.rsplit("|---", 1)[0] + "|"
            for i, line in enumerate(lines)]


def report_with_tables(report: str) -> str:
    tables = dict(pilot_tables())
    report = fill(report, "parity table", parity_table())
    report = fill(report, "spend table", spend_table())
    report = fill(report, "plan table", plan_table())
    report = fill(report, "recommendation", [results.read(PLAN)["recommended"]["reason"]])
    if (ROOT / "results" / f"{JUDGE}.json").exists():
        report = fill(report, "judge table", [*judge_confusion(), "", *without_source(judge_table())])
    same = SAME_TASKS.format(results.read(PILOT)["same_tasks_as_extra_arm"]["extra_arm"])
    for name, title in (("mmlu table", "Pilot, MMLU-Pro"), ("code table", "Pilot, LiveCodeBench"),
                        ("same tasks table", same),
                        ("bank table", "The bank's five models on the same tasks"), ("latency table", "Latency"),
                        ("noise table", "Run-to-run noise: the same MMLU-Pro tasks asked twice")):
        if title in tables:
            report = fill(report, name, without_source(tables[title]))
    return report


if __name__ == "__main__":
    OUT.write_text(render())
    print(f"wrote {OUT.relative_to(ROOT)}")
    if REPORT.exists():
        REPORT.write_text(report_with_tables(REPORT.read_text()))
        print(f"updated the generated tables in {REPORT.relative_to(ROOT)}")
