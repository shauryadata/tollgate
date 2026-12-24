"""The tables of Gate 2B, for docs/live/NUMBERS.md and for the gate report.

Each table is (title, lines, source). The values are looked up in results/live and nothing is computed here.
"""

from __future__ import annotations

from tollgate import results
from tollgate.live.pages import (
    cents,
    exact_usd,
    grid,
    integer,
    listing,
    pct,
    pct2,
    rate,
    usd,
    value,
    with_interval,
    without_source,
    yes,
)

R, E = "live/routing", "live/evaluation"
FAMILY = {"mmlu_pro": "MMLU-Pro", "livecodebench": "LiveCodeBench"}
WORKLOAD = {"pooled": "Pooled", **FAMILY}
MENU = {"claude5": "Five Claude arms", "claude3": "One arm per Claude model", "bank5": "The bank's five models",
        "all10": "All ten"}
PROTOCOL = {"60_splits": "60 splits", "cold_start": "Cold start"}
NOT_FEASIBLE = "not feasible"

Table = tuple[str, list[str], str]


def points(v: float, sign: str = "+") -> str:
    """Hundredths, with one decimal. A value that rounds to zero has no sign."""
    x = round(100 * v, 1)
    return f"{x:{sign}.1f}" if x else "0.0"


def bracket(i: dict, low: str = "low", high: str = "high") -> str:
    return f"[{points(i[low], '')}, {points(i[high], '')}]"


def gain(row: dict, name: str = "gain", interval: str = "gain_interval") -> str:
    """A gain in points with its interval, or that the budget buys no plan at all."""
    if not row.get("feasible", True):
        return NOT_FEASIBLE
    v = row[name]["mean"] if isinstance(row[name], dict) else row[name]
    return f"{points(v)} {bracket(row[interval])}" if row.get(interval) else points(v)


def of(row: dict, name: str, fmt=pct) -> str:
    return fmt(row[name]) if row.get("feasible", True) else NOT_FEASIBLE


def rows_table(columns: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(columns) + " |", "|---" * len(columns) + "|",
            *("| " + " | ".join(r) + " |" for r in rows)]


def budgets(rows: list[dict]) -> list[float]:
    return sorted({r["budget"] for r in rows})


def arms() -> list[str]:
    return list(results.read(R)["arms"])


def answer() -> Table:
    return "The answer", [results.read(R)["headline"]["answer"]], f"`{R}` `headline/answer`"


def headline() -> Table:
    rows = []
    for at, name in (("at_25pct", "25%"), ("at_50pct", "50%")):
        key = f"headline/{at}"
        rows += [
            (f"Category router at {name} of the reference's cost", R, f"{key}/quality", pct),
            (f"Best mix of single arms at {name}", R, f"{key}/mix", pct),
            (f"**Gain at {name}, points, 95% interval**", R, key, gain),
            (f"Spread of the gain over the 60 splits at {name}, 5th to 95th percentile", R, f"{key}/gain_spread",
             lambda v: bracket(v, "p5", "p95")),
            (f"The resamples' own percentiles at {name}, not moved to the estimate", R, f"{key}/gain_interval",
             lambda v: bracket(v, "raw_low", "raw_high"))]
    return "The headline", listing(rows), ""


def single_arms(workload: str) -> Table:
    at = f"single_arms[workload={workload},option=<id>]"
    rows = [("Quality, 95% interval", E, f"{at}/quality", with_interval),
            ("List cost per task, mean", E, f"{at}/cost_usd", usd),
            ("Cost, share of `opus-xhigh`", E, f"{at}/cost_share_of_reference", pct),
            ("Cut off by `max_tokens`", E, f"{at}/cut_off/share", pct2), ("Refused", E, f"{at}/refused/share", pct2),
            ("No answer could be read", E, f"{at}/unreadable/share", pct2)]
    return f"Single arms, {WORKLOAD[workload]}", grid(arms(), rows, "Arm"), ""


def bank_models() -> Table:
    names = [r["option"] for r in results.read(E)["single_arms"]
             if r["workload"] == "pooled" and r["option"] not in arms()]
    rows = [(f"{WORKLOAD[w]}: {label}", E, f"single_arms[workload={w},option=<id>]/{key}", fmt) for w in WORKLOAD
            for label, key, fmt in (("quality under our graders", "quality", with_interval),
                                    ("cost per task, mean", "cost_usd", usd))]
    return "The bank's five models on the same tasks", grid(names, rows, "Model"), ""


def frontier(menu: str, protocol: str) -> Table:
    found = [r for r in results.read(R)["frontiers"] if r["menu"] == menu and r["protocol"] == protocol]
    cell = {(r["workload"], r["router"], r["budget"]): r for r in found}
    rows = [[WORKLOAD[w], pct(b, 0), of(cell[w, "category", b], "mix"), of(cell[w, "category", b], "quality"),
             gain(cell[w, "category", b]), gain(cell[w, "family", b]), of(cell[w, "oracle", b], "quality")]
            for w in WORKLOAD for b in budgets(found) if (w, "category", b) in cell]
    return (f"{MENU[menu]}, {PROTOCOL[protocol].lower()}", rows_table(
        ["Workload", "Budget", "Best mix", "Category router", "Its gain, points", "Family router's gain, points",
         "Oracle"], rows), f"`{R}` `frontiers[menu={menu},protocol={protocol},...]`")


def menus() -> Table:
    found = [r for r in results.read(R)["frontiers"] if r["router"] == "category" and r["protocol"] == "60_splits"]
    cell = {(r["menu"], r["workload"], r["budget"]): r for r in found}
    rows = [[MENU[m], WORKLOAD[w], *(gain(cell[m, w, b]) for b in budgets(found))] for m in MENU for w in WORKLOAD
            if (m, w, budgets(found)[0]) in cell]
    return ("Gain of the category router on every menu, points, 60 splits", rows_table(
        ["Menu", "Workload", *(pct(b, 0) for b in budgets(found))], rows),
        f"`{R}` `frontiers[router=category,protocol=60_splits,...]/gain`")


def more_arms() -> Table:
    found = [r for r in results.read(R)["more_arms"] if r["protocol"] == "60_splits"]
    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), gain(r, "router_gain", "router_gain_interval"),
             gain(r, "mix_gain", "mix_gain_interval")] for r in found]
    return ("Five arms against one arm per model, at equal budget, points", rows_table(
        ["Workload", "Budget", "Category router", "Best mix"], rows), f"`{R}` `more_arms[protocol=60_splits,...]`")


def effort() -> Table:
    rows = [[FAMILY[r["family"]], f"`{r['from']}` to `{r['to']}`",
             f"{points(r['quality']['difference'])} {bracket(r['quality'])}",
             f"{r['quality']['better']} and {r['quality']['worse']}", f"{r['cost_ratio']:.2f}",
             f"{pct(r['from_thought']['share'])} to {pct(r['to_thought']['share'])}",
             f"{pct(r['from_cut_off']['share'])} to {pct(r['to_cut_off']['share'])}"]
            for r in results.read(E)["effort"]]
    return ("More effort inside one model, on the same tasks", rows_table(
        ["Family", "Step", "Quality, points", "Tasks better and worse", "Cost ratio", "Answers with any thinking",
         "Cut off"], rows), f"`{E}` `effort`")


def noise() -> Table:
    rows = [(f"{name}: {label}", E, f"noise[arm=<id>,family={f}]/{key}", fmt) for f, name in FAMILY.items()
            for label, key, fmt in (("tasks asked twice", "tasks", integer),
                                    ("correctness changed", "changed", with_interval))]
    return "Run-to-run noise", grid(arms(), rows, "Arm"), ""


def two_samples(workload: str = "pooled") -> Table:
    found = [r for r in results.read(R)["two_samples"]["rows"] if r["workload"] == workload]
    cell = {(r["policy"], r["budget"]): r for r in found}
    rows = [[pct(b, 0), of(cell["oracle", b], "first"), of(cell["oracle", b], "second"),
             gain(cell["oracle", b], "drop", "drop_interval"), gain(cell["category", b], "drop", "drop_interval"),
             gain(cell["oracle", b], "gain_on_second", "gain_on_second_interval")] for b in budgets(found)]
    return (f"The oracle on one sample and on two, {WORKLOAD[workload]}", rows_table(
        ["Budget", "Oracle on its own answers", "On second answers", "Its luck, points", "The router's, points",
         "Oracle over the best mix on second answers, points"], rows),
        f"`{R}` `two_samples/rows[workload={workload},...]`")


def learning() -> Table:
    found = results.read(R)["learning_curve"]
    cell = {(r["share"], r["router"], r["budget"]): r for r in found}
    rows = [[f"{integer(cell[s, 'category', 0.25]['fitted_tasks'])} ({pct(s, 0)})",
             *(gain(cell[s, router, b], "gain", "interval") for router in ("category", "family") for b in (0.25, 0.5))]
            for s in sorted({r["share"] for r in found})]
    return ("Gain by the number of graded tasks, pooled, points", rows_table(
        ["Fitted tasks", "Category router at 25%", "at 50%", "Family router at 25%", "at 50%"], rows),
        f"`{R}` `learning_curve`")


def precision() -> Table:
    found, rest = results.read(R)["precision"], results.read(E)["price_of_the_rest"]
    cell = {(r["mmlu_pro_tasks"], r["budget"]): r for r in found}
    rows = [[f"{integer(n)}{', expected' if cell[n, 0.25]['expected'] else ''}",
             *(f"{points(cell[n, b]['half_width'], '')} points" for b in (0.25, 0.5)),
             f"{cents(rest['usd_for_the_rest'])} for {integer(rest['tasks_left'])} more tasks on five arms"
             if cell[n, 0.25]["expected"] else "nothing, they are bought"] for n in sorted(
                 {r["mmlu_pro_tasks"] for r in found})]
    return ("Half the width of the headline's interval, by the number of MMLU-Pro tasks", rows_table(
        ["MMLU-Pro tasks", "At 25%", "At 50%", "What it would still cost"], rows),
        f"`{R}` `precision`, `{E}` `price_of_the_rest`. All coding tasks are in every row")


def curse(workload: str = "pooled") -> Table:
    found = [r for r in results.read(R)["optimizers_curse"] if r["workload"] == workload]
    rows = [[PROTOCOL[r["protocol"]], r["router"], pct(r["budget"], 0), of(r, "planned"), of(r, "delivered"),
             of(r, "gap", points), of(r, "overspend", lambda v: f"{points(v)}%")]
            for r in sorted(found, key=lambda r: (r["protocol"], r["router"], r["budget"]))]
    return (f"Planned against delivered quality, {WORKLOAD[workload]}", rows_table(
        ["Protocol", "Router", "Budget", "Planned", "Delivered", "Gap, points", "Overspend"], rows),
        f"`{R}` `optimizers_curse[workload={workload},...]`")


def categories() -> Table:
    found, picks = results.read(E)["by_category"], results.read(R)["picks"]
    cell = {(r["category"], r["arm"]): r for r in found}
    sent = {(p["budget"], p["category"]): f"`{p['arm']}` ({pct(p['share'], 0)})" for p in picks}
    rows = []
    for c in dict.fromkeys(r["category"] for r in found):
        family, name = c.split(":")
        rows.append([f"{FAMILY[family]}, {name}", integer(cell[c, arms()[0]]["tasks"]),
                     *(pct(cell[c, a]["quality"]["share"], 0) for a in arms()),
                     *(sent.get((b, c), NOT_FEASIBLE) for b in (0.25, 0.5))])
    return ("Quality by category, and where the category router sends each one", rows_table(
        ["Category", "Tasks", *(f"`{a}`" for a in arms()), "Sent to at 25% (share)", "Sent to at 50% (share)"], rows),
        f"`{E}` `by_category`, `{R}` `picks`")


def category_costs() -> Table:
    found = results.read(E)["by_category"]
    cell = {(r["category"], r["arm"]): r["cost_usd"] for r in found}
    rows = [[f"{FAMILY[c.split(':')[0]]}, {c.split(':')[1]}", *(usd(cell[c, a]) for a in arms())]
            for c in dict.fromkeys(r["category"] for r in found)]
    return ("List cost per task by category", rows_table(["Category", *(f"`{a}`" for a in arms())], rows),
            f"`{E}` `by_category`")


def bank_check() -> Table:
    rows = [[f"{r['router'].capitalize()} router", gain(r["here"]), points(r["gate_1"]["mean"]),
             bracket(r["gate_1"], "p5", "p95")] for r in results.read(R)["bank_check"]]
    return ("The bank's models at 50% of `deepseek-v4-pro`'s cost, gain in points", rows_table(
        ["Router", "Here, 95% interval", "Gate 1, all bank tasks", "Gate 1's spread over 60 splits"], rows),
        f"`{R}` `bank_check`, `bank` `sixty_splits`")


VARIANT = {"without_flagged_tasks": "Without the tasks flagged from their text",
           "without_flagged_tasks_or_the_two_found_from_answers":
           "Also without the two that Gate 2A found from answers",
           "the_banks_own_scores": "The bank's own scores in place of ours",
           "shuffled_categories": "Control: category labels shuffled inside each family"}


def sensitivity() -> Table:
    full = {(r["menu"], r["workload"], r["protocol"], r["budget"]): r for r in results.read(R)["frontiers"]
            if r["router"] == "category"}
    groups: dict[tuple, dict] = {}
    for r in results.read(R)["sensitivity"]:
        groups.setdefault((r["variant"], r["menu"], r["workload"], r["protocol"]), {})[r["budget"]] = r
    rows = []
    for (variant, menu, workload, protocol), at in groups.items():
        rows.append([VARIANT[variant], f"{MENU[menu]}, {WORKLOAD[workload]}", PROTOCOL[protocol],
                     *(gain(at[b], "gain", "interval") if at[b]["gain"] else NOT_FEASIBLE for b in (0.25, 0.5)),
                     *(gain(full[menu, workload, protocol, b]) for b in (0.25, 0.5))])
    return ("Sensitivity of the gain, category router, points", rows_table(
        ["Variant", "Menu and workload", "Protocol", "At 25%", "At 50%", "As reported, 25%", "As reported, 50%"], rows),
        f"`{R}` `sensitivity`")


# What the refusals of Dec 23 changed


def refusals() -> Table:
    found = results.read(E)["refusals"]
    names = [f"`{a}`" for a in dict.fromkeys(["haiku-off", "haiku-low", *arms()])]
    cell = {(r["group"], f"`{r['arm']}`"): r["refused"] for r in found}
    rows = [[g, *(f"{integer(c['count'])} of {integer(c['of'])}" if (c := cell.get((g, a))) else "" for a in names)]
            for g in dict.fromkeys(r["group"] for r in found)]
    return "Refused answers, by prompt", rows_table(["Prompt and time", *names], rows), f"`{E}` `refusals`"


def refused_by_category() -> Table:
    file = "live/refusal_check"
    found = results.read(file)["block_1_by_category"]
    cell, names = {(r["category"], r["arm"]): r for r in found}, results.read(file)["runs"]
    order = [r["arm"] for r in names if (r["run"], r["family"]) == ("b1", "mmlu_pro")]
    order = sorted(order, key=["haiku-off", "haiku-med", "haiku-high", "sonnet-low", "sonnet-med", "opus-xhigh"].index)
    rows = [[c, integer(cell[c, order[0]]["of"]), *(integer(cell[c, a]["refused"]) for a in order)]
            for c in dict.fromkeys(r["category"] for r in found)]
    return ("Refused in block 1 by subject, the bank's MMLU-Pro prompt", rows_table(
        ["Subject", "Questions", *(f"`{a}`" for a in order)], rows), f"`{file}` `block_1_by_category`")


def refused_since() -> Table:
    file = "live/refusals_since"
    rows = []
    for r in results.read(file)["tasks"]:
        refused, answered = ([f"`{a}`" for a in dict.fromkeys(x["arm"] for x in r[k])] for k in ("refused", "answered"))
        nobody = "no arm" if len(refused) > 1 else "no other arm was asked"
        rows.append([f"`{r['task_id']}`", r["subset"], ", ".join(f"`{c}`" for c in r["categories"]),
                     ", ".join(refused), ", ".join(answered) or nobody])
    return ("Refused since the new prompt, task by task", rows_table(
        ["Task", "Subject or level", "The API's category", "Refused", "Answered"], rows), f"`{file}` `tasks`")


def prompts() -> Table:
    found = results.read(E)["prompts"]

    def both(r: dict, key: str, fmt) -> str:
        return f"{fmt(r['bank'][key])} to {fmt(r['answer_only'][key])}"

    rows = [[f"`{r['arm']}`", both(r, "quality", pct), f"{points(r['quality']['difference'])} {bracket(r['quality'])}",
             both(r, "list_cost_usd", usd), both(r, "input_tokens", integer), both(r, "thinking_tokens", integer),
             both(r, "visible_tokens", integer), both(r, "thought", lambda v: pct(v["share"], 0))] for r in found]
    return ("The same calibration questions under both prompts: the bank's to ours", rows_table(
        ["Arm", "Quality", "Difference, points", "List cost per question", "Input tokens", "Thinking tokens",
         "Visible tokens", "Answers with any thinking"], rows),
        f"`{E}` `prompts`. {integer(found[0]['tasks'])} MMLU-Pro questions, each asked twice under each prompt")


RUN_NAME = {"p1": "Calibration, Dec 22", "p2": "Calibration, asked again, Dec 22", "b1": "Block 1, Dec 23",
            "c0": "New calibration, Dec 23, until it was dropped"}


def retired_arms() -> Table:
    rows = [[f"`{r['arm']}`", RUN_NAME[r["run"]], FAMILY[r["family"]], integer(r["tasks"]), with_interval(r["quality"]),
             with_interval(r["quality_when_answered"]), rate(r["refused"]), usd(r["list_cost_usd"])]
            for r in results.read(E)["retired_arms"]]
    return ("The two arms that left the menu", rows_table(
        ["Arm", "Answers", "Family", "Tasks", "Quality, a refusal counts as wrong", "Quality where it answered",
         "Refused", "List cost per task"], rows), f"`{E}` `retired_arms`. The first arm answered the bank's MMLU-Pro "
        "prompt, the second one ours. Neither is in a menu")


def without_thinking() -> Table:
    def cell(v: dict) -> str:
        return f"{integer(v['count'])} of {integer(v['of'])}" if v["of"] else "no such answer"

    rows = [[f"`{r['arm']}`", cell(r["without_thinking"]), cell(r["with_thinking"])]
            for r in results.read(E)["refused_without_thinking"]]
    return ("Refused coding answers, with and without thinking", rows_table(
        ["Arm", "Refused of the answers without thinking", "Refused of the answers with thinking"], rows),
        f"`{E}` `refused_without_thinking`")


def token_limit() -> Table:
    found = results.read(E)["token_limit"]
    if not found:
        return "What the token limit took", ["The side check was not run."], f"`{E}` `token_limit`"
    rows = [[f"`{r['arm']}`", FAMILY[r["family"]], f"{integer(r['cut_off'])} of {integer(r['tasks'])}",
             integer(r["right_with_more_room"]), integer(r["still_cut_off"]), points(r["quality_it_would_add"]),
             cents(r["list_cost_usd"])] for r in found if r["cut_off"]]
    return ("What the token limit took", rows_table(
        ["Arm", "Family", "Cut off", "Right with 64,000 tokens", "Cut off again", "Would add, points",
         "List cost of asking again"], rows), f"`{E}` `token_limit`")


def shadow_prices() -> Table:
    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), of(r, "budget_usd_per_task", usd),
             of(r, "points_per_dollar", lambda v: f"{v:,.0f}"),
             of(r, "usd_per_extra_right_answer", lambda v: "more money buys nothing" if v is None else usd(v))]
            for r in results.read(R)["shadow_prices"]]
    return ("The shadow price of the budget, category router", rows_table(
        ["Workload", "Budget", "Budget per task", "Points per dollar", "Cost of one more right answer"], rows),
        f"`{R}` `shadow_prices`")


def spend() -> Table:
    s = results.read(E)["spend"]
    rows = [[r["run"], integer(r["requests"]), exact_usd(r["projected_before_usd"]), exact_usd(r["billed_usd"])]
            for r in [*s["runs"], {"run": "total", **s["total"]}]]
    return ("Spend of Gate 2B", rows_table(["Run", "Requests", "Projected before the run", "Billed"], rows),
            f"`{E}` `spend`. The cap was {cents(s['cap_usd'])}")


def parity() -> Table:
    at, file = "gate_2b", "live/grader_parity"
    rows = [("Answers graded", "cells", integer), ("Same score as the bank", "agreement", pct2),
            ("Target", "target", pct), ("Ours 1, bank 0", "counts/ours_1_bank_0", integer),
            ("Ours 0, bank 1", "counts/ours_0_bank_1", integer),
            ("Cut-off answers, which score 0 here", "cut_off/cells", integer),
            ("Of those, scored 1 by the bank", "cut_off/bank_scores_1", integer),
            ("Same score with the cut-off rule", "with_the_cut_off_rule/agreement", pct2)]
    return ("Our graders on the bank's answers to every task in use", rows_table(
        ["", *FAMILY.values()], [[label, *(value(file, f"{at}/{f}/{key}", fmt) for f in FAMILY)]
                                 for label, key, fmt in rows]), f"`{file}` `{at}`")


def stop_rule() -> Table:
    file = "live/stop_rule"
    found = results.read(file)["applied"]
    rows = [[label, *(fmt(a[key]) for a in found)] for label, key, fmt in (
        ("Spent", "spent_usd", cents), ("Gate total at the measured means", "total_usd", cents),
        ("Gate total with the safety factor of 1.5", "total_with_the_safety_factor_usd", cents),
        ("Cap", "cap_usd", cents), ("MMLU-Pro tasks planned", "mmlu_pro_planned", integer),
        ("MMLU-Pro tasks kept", "mmlu_pro_kept", integer))]
    return ("The stop rule on cost", rows_table(["", *(a["when"].capitalize() for a in found)], rows),
            f"`{file}` `applied`")


def checks() -> Table:
    return "Checks of the run and of the analysis", listing([
        ("MMLU-Pro tasks in every table", E, "tasks/in_every_table/mmlu_pro", integer),
        ("LiveCodeBench tasks in every table", E, "tasks/in_every_table/livecodebench", integer),
        ("Tasks left out because an arm has no answer", E, "tasks/left_out", lambda v: str(len(v))),
        ("Resamples behind each interval", R, "resamples", integer),
        ("Largest difference between the two ways to score a split", R, "largest_path_difference",
         lambda v: f"{v:.0e}"),
        ("The interval on made-up data: covers the truth, lowest and mean", "live/interval_check_4000",
         "summary/centered/covers_the_truth", lambda v: f"{pct(v[0], 0)}, {pct(v[1], 0)}"),
        ("False claims of a gain on made-up data, if copies of a task may be on both sides", "live/interval_check_4000",
         "summary/apart/false_claims", lambda v: pct(v[0], 0)),
        ("False claims of a gain on made-up data, as used here", "live/interval_check_4000",
         "summary/centered/false_claims", lambda v: pct(v[0], 0)),
        ("Prices, models, and accounting are as the docs say, first check", "live/api_check_2b", "all_ok", yes),
        ("The same, on the probe of the new prompt", "live/api_check_2b_probe", "all_ok", yes)]), ""


def calibration() -> Table:
    """All five arms on the calibration tasks: MMLU-Pro with the new prompt, coding from two runs."""
    at = "calibration[arm=<id>,family={}]"
    rows = [(f"{name}: {label}", E, f"{at.format(f)}/{key}", fmt) for f, name in FAMILY.items() for label, key, fmt in
            (("tasks", "tasks", integer), ("quality", "quality", with_interval),
             ("output tokens, mean", "output_tokens/mean", integer), ("answers with any thinking", "thought", rate),
             ("list cost, mean", "list_cost_usd/mean", usd), ("cut off by `max_tokens`", "truncated", rate))]
    return "Calibration tasks, all five arms", grid(arms(), rows, "Arm"), ""


# In the order of the page. The report takes some of them by name.
TABLES = {
    "headline": headline, "spend": spend, "stop rule": stop_rule, "checks": checks, "parity": parity,
    "refusals": refusals, "refused by category": refused_by_category, "refused since": refused_since,
    "prompts": prompts, "retired arms": retired_arms, "without thinking": without_thinking,
    "calibration": calibration, "pooled arms": lambda: single_arms("pooled"),
    "mmlu arms": lambda: single_arms("mmlu_pro"), "code arms": lambda: single_arms("livecodebench"),
    "bank models": bank_models, "claude5": lambda: frontier("claude5", "60_splits"),
    "claude5 cold": lambda: frontier("claude5", "cold_start"), "claude3": lambda: frontier("claude3", "60_splits"),
    "bank5": lambda: frontier("bank5", "60_splits"), "all10": lambda: frontier("all10", "60_splits"),
    "claude3 cold": lambda: frontier("claude3", "cold_start"), "bank5 cold": lambda: frontier("bank5", "cold_start"),
    "all10 cold": lambda: frontier("all10", "cold_start"), "menus": menus, "more arms": more_arms, "effort": effort,
    "noise": noise, "two samples": two_samples, "two samples mmlu": lambda: two_samples("mmlu_pro"),
    "two samples code": lambda: two_samples("livecodebench"), "learning": learning, "precision": precision,
    "curse": curse,
    "curse mmlu": lambda: curse("mmlu_pro"), "curse code": lambda: curse("livecodebench"), "categories": categories,
    "category costs": category_costs, "bank check": bank_check, "sensitivity": sensitivity, "token limit": token_limit,
    "shadow prices": shadow_prices,
}


def for_report(name: str) -> list[str]:
    """A table without its Source column. The report names the file and the key under each table."""
    _, lines, source = (answer if name == "answer" else TABLES[name])()
    return lines if source else without_source(lines)


def page() -> list[str]:
    """The Gate 2B part of docs/live/NUMBERS.md."""
    out = ["# Gate 2B: the full run and the routing analysis", "", results.read(R)["headline"]["answer"], "",
           "How to read it:", "",
           "- Gains are in points of quality: 1 point is 1 right answer more in 100. Brackets hold a 95% interval.",
           "  `docs/live/ANALYSIS-PLAN-2B.md` says how each number is made, and was committed before the answers.",
           "- Budgets are shares of the mean list cost of `opus-xhigh`. For the bank's models it is `deepseek-v4-pro`.",
           "- On MMLU-Pro Claude answered this project's own prompt, which asks for the letter only. The bank's models",
           "  answered the bank's prompt. So the two are compared on LiveCodeBench alone.",
           "- Results with all ten options mix two kinds of cost: list price for Claude, and what the bank's",
           "  provider billed in September 2026.", ""]
    for build in TABLES.values():
        title, lines, source = build()
        out += [f"## {title}", "", *lines, ""] + ([f"Source: {source}.", ""] if source else [])
    return out
