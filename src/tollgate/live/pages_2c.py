"""The tables of Gate 2C, for docs/live/NUMBERS.md and for the gate report.

Each table is (title, lines, source). The values are looked up in results/live and nothing is computed here. A table
whose results file is not built yet is left out of the page.
"""

from __future__ import annotations

from collections.abc import Callable

from tollgate import results
from tollgate.live.pages import (
    cents,
    exact_usd,
    grid,
    integer,
    listing,
    pct,
    pct2,
    usd,
    value,
    with_interval,
    without_source,
    yes,
)
from tollgate.live.pages_2b import FAMILY, NOT_FEASIBLE, WORKLOAD, Table, bracket, gain, of, points, rows_table

A, B, C, CW = "live/effort", "live/saving", "live/escalation", "live/escalation_wide"
CHECK, CALIBRATION, BLOCK_1 = "live/escalation_check", "live/effort_calibration", "live/effort_after_block_1"
MENU = {"claude5": "the five arms of Gate 2B", "wide": "the wide menu"}
STEP = "`{}` to `{}`"
POLICY = {"logistic": "**Escalation router (logistic regression, primary)**", "boosted": "Gradient boosting",
          "levels": "Category and thinking level", "two_probes": "Two probes", "category_probe": "Control: category "
          "router, probe paid", "shuffled": "Control: signals shuffled", "random": "Control: escalation at random",
          "category": "Category router, asked directly"}
FIXED = {"escalation": "Escalation router", "category_probe": "Category router, probe paid",
         "category": "Category router, asked directly"}
PREDICTOR = {"logistic": "Logistic regression", "category_probe": "Category means alone"}


def share(v: float) -> str:
    """A share in percent. A value that rounds to zero is written without a sign."""
    text = pct(v)
    return text.lstrip("-") if text.strip("-0.%") == "" else text


def tiny(v: float) -> str:
    return "0" if v == 0 else f"{v:.0e}"


def built(file: str) -> bool:
    return (results.RESULTS / f"{file}.json").exists()


def share_interval(row: dict, name: str = "saving", interval: str = "saving_interval") -> str:
    """A saving in percent with its interval. Empty where the best mix reaches the router's quality in no split."""
    if not row.get("feasible", True):
        return NOT_FEASIBLE
    if row.get(name) is None:
        return "the mix never reaches it"
    i = row.get(interval)
    if not i or i["low"] is None:
        return share(row[name])
    return f"{share(row[name])} [{share(i['low'])}, {share(i['high'])}]"


def with_spread(row: dict, name: str = "gain_over_category") -> str:
    """Points with a 95% interval where there is one, else with the 5th to 95th percentile of the splits."""
    if not row.get("feasible", True) or row.get(name) is None:
        return NOT_FEASIBLE
    v = row[name]
    if row.get(f"{name}_interval"):
        return f"{points(v['mean'])} {bracket(row[f'{name}_interval'])}"
    return f"{points(v['mean'])} ({points(v['p5'])} to {points(v['p95'])})"


def menu_arms() -> list[str]:
    return results.read(A)["menus"]["wide"]


# The three numbers


def fine(v: float, sign: str = "+") -> str:
    """Hundredths, with two decimals. One decimal would hide on which side of zero a headline's interval ends."""
    x = round(100 * v, 2)
    return f"{x:{sign}.2f}" if x else "0.00"


def fine_interval(v: float, i: dict) -> str:
    return f"{fine(v)} [{fine(i['low'], '')}, {fine(i['high'], '')}]"


def numbers() -> Table:
    def added(v: dict) -> str:
        return fine_interval(v["mix_difference"], v["mix_interval"])

    def escalated(v: dict) -> str:
        return fine_interval(v["gain_over_category"]["mean"], v["gain_over_category_interval"])

    rows = []
    if built(A):
        rows += [("**A. Best mix of `wide` minus best mix of `claude5` at 25%, points, 95% interval**", A, "number",
                  added), ("A. The same at 50%", A, "at_50pct", added)]
    if built(B):
        rows += [("**B. Saving of the category router at equal quality at 25%, `claude5`, 95% interval**", B, "number",
                  share_interval),
                 ("B. What the best mix pays for that quality, as a share of `opus-xhigh`", B, "number/mix_needs", pct),
                 ("B. The same saving at 50%", B, "at_50pct", share_interval),
                 ("B. What the best mix pays at 50%", B, "at_50pct/mix_needs", pct)]
    if built(C):
        rows += [("**C. Escalation router minus category router at 25%, `claude5`, points, 95% interval**", C,
                  "number", escalated), ("C. The same at 50%", C, "at_50pct", escalated)]
    return "The three numbers", listing(rows), ""


# Part A


def arms(workload: str) -> Table:
    at = f"arms[workload={workload},arm=<id>]"
    rows = [("Quality, 95% interval", A, f"{at}/quality", with_interval),
            ("List cost per task, mean", A, f"{at}/list_cost_usd", usd),
            ("Cost, share of `opus-xhigh`", A, f"{at}/cost_share_of_reference", pct),
            ("Billed cost per task, mean", A, f"{at}/billed_cost_usd", usd),
            ("Input tokens, mean", A, f"{at}/input_tokens", integer),
            ("Output tokens, mean", A, f"{at}/output_tokens", integer),
            ("Thinking tokens, mean", A, f"{at}/thinking_tokens", integer),
            ("Answers with any thinking", A, f"{at}/thought/share", pct),
            ("Cut off by `max_tokens`", A, f"{at}/cut_off/share", pct2), ("Refused", A, f"{at}/refused/share", pct2),
            ("No answer could be read", A, f"{at}/unreadable/share", pct2)]
    return f"Seven arms on the same tasks, {WORKLOAD[workload]}", grid(menu_arms(), rows, "Arm"), ""


def against_reference() -> Table:
    rows = [[f"`{r['arm']}`", WORKLOAD[r["workload"]], integer(r["tasks"]),
             f"{points(r['difference'])} {bracket(r['interval'])}", f"{r['better']} and {r['worse']}",
             pct(r["cost_ratio"]), yes(r["interval_excludes_zero"]), yes(r["interval_above_minus_margin"])]
            for r in results.read(A)["against_reference"]]
    return ("Each new arm against `opus-xhigh` on the same tasks", rows_table(
        ["Arm", "Workload", "Tasks", "Quality minus `opus-xhigh`'s, points", "Tasks better and worse",
         "Cost, share of `opus-xhigh`", "Interval excludes 0", "Interval lies above -1.0"], rows),
        f"`{A}` `against_reference`. The margin of one point was fixed in the plan")


def steps() -> Table:
    def price(r: dict) -> str:
        if r["usd_per_extra_right_answer"] is not None:
            return usd(r["usd_per_extra_right_answer"])
        return "it buys no right answer" if r["added_cost_usd"] > 0 else "it costs less"

    rows = [[STEP.format(r["from"], r["to"]), WORKLOAD[r["workload"]],
             f"{points(r['difference'])} {bracket(r['interval'])}", f"{r['better']} and {r['worse']}",
             f"{r['cost_ratio']:.2f}", usd(r["added_cost_usd"]), price(r)] for r in results.read(A)["steps"]]
    return ("Every effort step of every model", rows_table(
        ["Step", "Workload", "Quality, points", "Tasks better and worse", "Cost ratio", "Added cost per task",
         "Cost of one more right answer"], rows), f"`{A}` `steps`. Every task takes the step")


def shadow_prices(menu: str) -> Table:
    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), of(r, "budget_usd_per_task", usd),
             of(r, "points_per_dollar", lambda v: f"{v:,.0f}"),
             of(r, "usd_per_extra_right_answer", lambda v: "more money buys nothing" if v is None else usd(v))]
            for r in results.read(A)["shadow_prices"][menu]]
    return (f"The shadow price of the budget, category router, {MENU[menu]}", rows_table(
        ["Workload", "Budget", "Budget per task", "Points per dollar", "Cost of one more right answer"], rows),
        f"`{A}` `shadow_prices/{menu}`")


def added() -> Table:
    def cell(r: dict, name: str) -> str:
        if f"{name}_difference" not in r:
            return NOT_FEASIBLE
        return f"{points(r[f'{name}_difference'])} {bracket(r[f'{name}_interval'])}"

    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), *(cell(r, n) for n in ("mix", "category", "family"))]
            for r in results.read(A)["menu_difference"]]
    return ("What the new arms add at equal budget: `wide` minus `claude5`, points", rows_table(
        ["Workload", "Budget", "Best mix of single arms", "Category router", "Family router"], rows),
        f"`{A}` `menu_difference`. The best mix is chosen with hindsight, so its difference cannot be below zero")


def frontier(file: str, menu: str) -> Table:
    found = [r for r in results.read(file)["frontiers" if file == A else "rows"] if r["menu"] == menu]
    cell = {(r["workload"], r["router"], r["budget"]): r for r in found}
    rows = [[WORKLOAD[w], pct(b, 0), of(cell[w, "category", b], "mix"), of(cell[w, "category", b], "quality"),
             gain(cell[w, "category", b]), gain(cell[w, "family", b]), of(cell[w, "oracle", b], "quality")]
            for w in WORKLOAD for b in sorted({r["budget"] for r in found})]
    key = "frontiers" if file == A else "rows"
    return (f"Routers against the best mix, {MENU[menu]}, 60 splits", rows_table(
        ["Workload", "Budget", "Best mix", "Category router", "Its gain, points", "Family router's gain, points",
         "Oracle"], rows), f"`{file}` `{key}[menu={menu},...]`")


def picks() -> Table:
    found = results.read(A)
    cell = {(r["category"], r["arm"]): r for r in found["by_category"]}
    sent = {(p["budget"], p["category"]): f"`{p['arm']}` ({pct(p['share'], 0)})" for p in found["picks"]}
    names, rows = menu_arms(), []
    for c in dict.fromkeys(r["category"] for r in found["by_category"]):
        family, name = c.split(":")
        rows.append([f"{FAMILY[family]}, {name}", integer(cell[c, names[0]]["tasks"]),
                     *(pct(cell[c, a]["quality"]["share"], 0) for a in names),
                     *(sent.get((b, c), NOT_FEASIBLE) for b in (0.25, 0.5))])
    return ("Quality by category on the wide menu, and where the category router sends each one", rows_table(
        ["Category", "Tasks", *(f"`{a}`" for a in names), "Sent to at 25% (share)", "Sent to at 50% (share)"], rows),
        f"`{A}` `by_category`, `picks`")


def curse() -> Table:
    found = [r for r in results.read(A)["optimizers_curse"] if r["router"] == "category"]
    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), of(r, "planned"), of(r, "delivered"), of(r, "gap", points),
             of(r, "overspend", lambda v: f"{points(v)}%")] for r in found]
    return ("Planned against delivered quality, category router, wide menu", rows_table(
        ["Workload", "Budget", "Planned", "Delivered", "Gap, points", "Overspend"], rows),
        f"`{A}` `optimizers_curse[router=category,...]`")


def two_samples(menu: str) -> Table:
    found = [r for r in results.read(A)["two_samples"]["rows"][menu] if r["workload"] == "pooled"]
    cell = {(r["policy"], r["budget"]): r for r in found}
    rows = [[pct(b, 0), of(cell["oracle", b], "first"), of(cell["oracle", b], "second"),
             gain(cell["oracle", b], "drop", "drop_interval"), gain(cell["category", b], "drop", "drop_interval"),
             gain(cell["oracle", b], "gain_on_second", "gain_on_second_interval")]
            for b in sorted({r["budget"] for r in found})]
    return (f"The oracle on one sample and on two, pooled, {MENU[menu]}", rows_table(
        ["Budget", "Oracle on its own answers", "On second answers", "Its luck, points", "The router's, points",
         "Oracle over the best mix on second answers, points"], rows), f"`{A}` `two_samples/rows/{menu}`")


def noise() -> Table:
    rows = [[f"`{r['arm']}`", FAMILY[r["family"]], integer(r["tasks"]), with_interval(r["changed"]),
             pct(r["quality_first"]), pct(r["quality_second"])] for r in results.read(A)["noise"]]
    return ("Run-to-run noise of the new arms: the same tasks asked twice", rows_table(
        ["Arm", "Family", "Tasks", "Correctness changed", "Right, first answer", "Right, second answer"], rows),
        f"`{A}` `noise`")


def calibration() -> Table:
    names = [a for a in menu_arms() if any(r["arm"] == a for r in results.read(A)["calibration"])]
    at = "calibration[arm=<id>,family={}]"
    rows = [(f"{name}: {label}", A, f"{at.format(f)}/{key}", fmt) for f, name in FAMILY.items() for label, key, fmt in
            (("tasks", "tasks", integer), ("quality", "quality", with_interval),
             ("thinking tokens, mean", "thinking_tokens/mean", integer),
             ("list cost, mean", "list_cost_usd/mean", usd),
             ("cut off by `max_tokens`", "truncated/share", pct2), ("refused", "refused/share", pct2))]
    return "The new arms on the calibration tasks", grid(names, rows, "Arm"), ""


def refusals() -> Table:
    rows = [[f"`{r['arm']}`", r["run"], FAMILY[r["family"]], integer(r["answers"]), integer(r["refused"]),
             integer(r["cut_off"])] for r in results.read(A)["refusals"]]
    return ("Refused and cut-off answers of the new arms, by run", rows_table(
        ["Arm", "Run", "Family", "Answers", "Refused", "Cut off"], rows), f"`{A}` `refusals`")


def spend() -> Table:
    s = results.read(A)["spend"]
    rows = [[r["run"], integer(r["requests"]), exact_usd(r["projected_before_usd"]), exact_usd(r["billed_usd"])]
            for r in [*s["runs"], {"run": "total", **s["total"]}]]
    return ("Spend of Gate 2C", rows_table(["Run", "Requests", "Projected before the run", "Billed"], rows),
            f"`{A}` `spend`. The cap was {cents(s['cap_usd'])}")


def projection(file: str) -> Table:
    when = {CALIBRATION: "after the calibration", BLOCK_1: "after block 1 of the main run"}[file]
    return f"The money rule {when}", listing([
        ("Spent", file, "spent_usd", cents), ("Gate total at the measured means", file, "total_usd", cents),
        ("Gate total with the safety factor of 1.5", file, "total_with_the_safety_factor_usd", cents),
        ("Cap", file, "cap_usd", cents), ("Both arms fit", file, "both_arms_fit", yes),
        ("Arms that the refusal rule takes out", file, "leaves_the_wide_menu", lambda v: ", ".join(v) or "none")]), ""


# Part B


def saving(file: str, menu: str) -> Table:
    key = "frontiers" if file == A else "rows"
    found = [r for r in results.read(file)[key] if r["menu"] == menu and r["router"] != "oracle"]
    rows = [[WORKLOAD[r["workload"]], r["router"], pct(r["budget"], 0), share_interval(r),
             of(r, "mix_needs", pct) if r.get("mix_needs") is not None else "",
             f"{r['mix_reaches_in_splits']} of {r['splits']}" if r["feasible"] else NOT_FEASIBLE, gain(r)]
            for r in sorted(found, key=lambda r: (list(WORKLOAD).index(r["workload"]), r["router"], r["budget"]))]
    return (f"The saving at equal quality, {MENU[menu]}", rows_table(
        ["Workload", "Router", "Budget", "Saving, 95% interval", "The mix pays, share of `opus-xhigh`",
         "Splits where the mix reaches the quality", "The same in points at equal cost"], rows),
        f"`{file}` `{key}[menu={menu},...]`")


# Part C


def policies(file: str, workload: str = "pooled") -> Table:
    found = [r for r in results.read(file)["policies"] if r["workload"] == workload]
    cell = {(r["policy"], r["budget"]): r for r in found}
    budgets = sorted({r["budget"] for r in found})
    rows = [[POLICY[p], *(with_spread(cell[p, b]) for b in budgets)] for p in POLICY if (p, budgets[0]) in cell
            and p != "category"]
    menu = results.read(file)["menu"]
    return (f"Every policy minus the category router, points, {WORKLOAD[workload]}, {MENU[menu]}", rows_table(
        ["Policy", *(pct(b, 0) for b in budgets)], rows),
        f"`{file}` `policies[workload={workload},...]/gain_over_category`. Brackets hold the 95% bootstrap interval "
        "of the primary. Parentheses hold the 5th to 95th percentile of the 60 splits")


def levels(file: str) -> Table:
    found = [r for r in results.read(file)["policies"] if r["policy"] == "logistic"]
    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), of(r, "quality"), of(r, "category"), of(r, "mix"),
             with_spread(r), with_spread(r, "gain_over_mix")] for r in found]
    menu = results.read(file)["menu"]
    return (f"The escalation router at every budget, {MENU[menu]}", rows_table(
        ["Workload", "Budget", "Escalation router", "Category router", "Best mix", "Minus the category router, points",
         "Minus the best mix, points"], rows), f"`{file}` `policies[policy=logistic,...]`")


def fixed_price(file: str) -> Table:
    found = results.read(file)["fixed_price"]
    cell = {(r["workload"], r["policy"], r["budget"]): r for r in found}

    def both(r: dict) -> str:
        return f"{pct(r['quality'])} at {pct(r['cost_share'])}" if r["feasible"] else NOT_FEASIBLE

    rows = [[WORKLOAD[w], pct(b, 0), *(both(cell[w, p, b]) for p in FIXED)]
            for w in WORKLOAD for b in sorted({r["budget"] for r in found})]
    menu = results.read(file)["menu"]
    return (f"One price set on the fitted side: quality, and what was spent, {MENU[menu]}", rows_table(
        ["Workload", "Budget asked for", *FIXED.values()], rows),
        f"`{file}` `fixed_price`. Means of 60 splits. What was spent is a share of the cost of `opus-xhigh`. Not the "
        "number of part C: a reading of the plan, shown beside it")


def prediction(file: str) -> Table:
    def cell(r: dict, key: str, fmt: Callable) -> str:
        return "one class only" if r[key] is None else fmt(r[key])

    rows = [[PREDICTOR[r["predictor"]], FAMILY[r["family"]], f"`{r['option']}`", pct(r["right"]),
             cell(r, "auc", lambda v: f"{v:.3f}"), cell(r, "brier", lambda v: f"{v:.3f}"),
             pct(r["cost_error"], 0), f"{points(r['cost_bias'])}%"]
            for r in results.read(file)["prediction"]["options"]]
    menu = results.read(file)["menu"]
    return (f"How good the guesses are on held-out tasks, {MENU[menu]}", rows_table(
        ["Predictor", "Family", "Option", "Right", "AUC of \"this answer is right\"", "Brier score",
         "Error of the guessed cost", "Its bias"], rows), f"`{file}` `prediction/options`. Means of 60 splits. The "
        "error of the cost is the mean absolute error over the mean cost")


def reliability(file: str) -> Table:
    found = [r for r in results.read(file)["prediction"]["reliability"] if r["predictor"] == "logistic"]
    rows = [[FAMILY[r["family"]], f"{pct(r['from'], 0)} to {pct(r['to'], 0)}", integer(r["answers"]),
             pct(r["guessed"]) if r["answers"] else "", pct(r["right"]) if r["answers"] else ""] for r in found]
    return ("Reliability of \"the probe is right\", logistic regression", rows_table(
        ["Family", "Guessed chance", "Held-out answers of all splits", "Mean guess", "Share right"], rows),
        f"`{file}` `prediction/reliability[predictor=logistic,...]`")


def guarantee(file: str) -> Table:
    def maybe(v, fmt=pct) -> str:
        return "nothing kept" if v is None else fmt(v)

    rows = [[FAMILY[r["family"]], integer(r["checked_on"]), f"{r['splits_that_keep_something']} of {r['splits']}",
             pct(r["kept"]), maybe(r["wrong_among_kept"], pct2), maybe(r["largest_wrong_among_kept"], pct2),
             f"{r['bound_held_in_splits']} of {r['splits']}"] for r in results.read(file)["guarantee"]]
    menu = results.read(file)["menu"]
    return (f"Keeping the probe's answer with at most 5% wrong, at 95% confidence, {MENU[menu]}", rows_table(
        ["Family", "Tasks the threshold is chosen on", "Splits that keep something", "Share of held-out tasks kept",
         "Wrong among the kept", "Largest in one split", "Splits at or below 5%"], rows), f"`{file}` `guarantee`")


def fit_shares(file: str) -> Table:
    found = [r for r in results.read(file)["fit_shares"] if r["workload"] == "pooled"]
    cell = {(r["share"], r["budget"]): r for r in found}
    budgets = sorted({r["budget"] for r in found})
    rows = [[pct(s, 0), *(with_spread(cell[s, b]) for b in budgets)] for s in sorted({r["share"] for r in found})]
    menu = results.read(file)["menu"]
    return (f"The escalation router minus the category router by the share of tasks fitted, pooled, {MENU[menu]}",
            rows_table(["Fitted", *(pct(b, 0) for b in budgets)], rows),
            f"`{file}` `fit_shares[workload=pooled,...]`. Points: the mean, with the 5th to 95th percentile of 60 "
            "splits")


def second_sample(file: str) -> Table:
    found = results.read(file)["second_sample"]
    rows = [[WORKLOAD[r["workload"]], pct(r["budget"], 0), integer(r["tasks"]), with_spread(r)]
            for r in found["rows"]]
    menu = results.read(file)["menu"]
    return (f"The policy scored on second answers, minus the category router on the same answers, {MENU[menu]}",
            rows_table(["Workload", "Budget", "Held-out tasks with a second answer, mean", "Gain, points"], rows),
            f"`{file}` `second_sample/rows`. {integer(found['tasks_with_a_second_answer'])} tasks have a second "
            "answer")


def ceiling(file: str) -> Table:
    found = [r for r in results.read(file)["ceiling"] if r["workload"] == "pooled"]
    cell = {(r["oracle"], r["scored_on"], r["budget"]): r for r in found}

    def q(*key) -> str:
        return NOT_FEASIBLE if cell[key]["quality"] is None else pct(cell[key]["quality"])

    rows = [[pct(b, 0), q("direct", "first", b), q("direct", "second", b), q("escalation", "first", b),
             q("escalation", "second", b), pct(cell["direct", "second", b]["mix"])]
            for b in sorted({r["budget"] for r in found})]
    menu = results.read(file)["menu"]
    return (f"The ceiling: an oracle on first answers, scored on second answers, pooled, {MENU[menu]}", rows_table(
        ["Budget", "Oracle, on its own answers", "On second answers", "Oracle with the probe paid, own answers",
         "On second answers", "Best mix on second answers"], rows),
        f"`{file}` `ceiling[workload=pooled,...]`. {integer(found[0]['tasks'])} tasks that every arm answered twice")


def why(file: str, family: str) -> Table:
    found = [r for r in results.read(file)["by_thinking"] if r["family"] == family]
    names = list(dict.fromkeys(r["arm"] for r in found))
    cell = {(r["tenth"], r["arm"]): r for r in found}
    probe, strong = names[0], names[-1]
    rows = [[str(t), integer(cell[t, probe]["tasks"]),
             f"{integer(cell[t, probe]['thinking_from'])} to {integer(cell[t, probe]['thinking_to'])}",
             *(pct(cell[t, a]["quality"], 0) for a in names),
             *(f"{cell[t, a]['cost_against_own_mean']:.2f}" for a in (probe, strong)),
             *(f"{cell[t, a]['points_per_dollar']:,.0f}" for a in names[1:])]
            for t in sorted({r["tenth"] for r in found})]
    return (f"Tasks by the probe's thinking length, {FAMILY[family]}", rows_table(
        ["Tenth", "Tasks", "Thinking tokens of the probe", *(f"Right: `{a}`" for a in names),
         *(f"Cost against its own mean: `{a}`" for a in (probe, strong)),
         *(f"Points per dollar: `{a}`" for a in names[1:])], rows), f"`{file}` `by_thinking[family={family},...]`")


def asked_twice(file: str) -> Table:
    found = results.read(file)["asked_twice"]
    names = list(next(r["arms_right"] for r in found if "arms_right" in r))
    rows = [[FAMILY[r["family"]], "differ" if r["answers"] == "differ" else "say the same", integer(r["tasks"]),
             pct(r["share_of_tasks"]), *((pct(r["first_right"]), pct(r["second_right"]),
                                          *(pct(r["arms_right"][a]) for a in names[1:])) if r["tasks"] else
                                         [""] * (1 + len(names)))] for r in found]
    return ("Asking the probe twice: when its two answers differ", rows_table(
        ["Family", "The two answers", "Tasks", "Share", "First right", "Second right",
         *(f"`{a}` right" for a in names[1:])], rows), f"`{file}` `asked_twice`. No policy, a table")


def checks() -> Table:
    def world(name: str, budget: float, key: str) -> str:
        return f"worlds[world={name},budget={budget}]/{key}"

    def pts(v) -> str:
        return points(v)

    rows = [(f"Made-up data, signals are noise: escalation minus category router at {pct(b, 0)}, points", CHECK,
             world("nothing", b, "mean_gain_over_category"), pts) for b in (0.25, 0.5)]
    rows += [(f"The same: datasets whose interval claims a gain at {pct(b, 0)}", CHECK,
              world("nothing", b, "claims_a_gain"), lambda v: pct(v, 0)) for b in (0.25, 0.5)]
    rows += [(f"Made-up data, signals carry something: the gain at {pct(b, 0)}, points", CHECK,
              world("something", b, "mean_gain_over_category"), pts) for b in (0.25, 0.5)]
    rows += [(f"The same: datasets whose interval finds it at {pct(b, 0)}", CHECK,
              world("something", b, "claims_a_gain"), lambda v: pct(v, 0)) for b in (0.25, 0.5)]
    rows += [("A gain that can be worked out, at 25% and 50%: worked out and found, points", CHECK, "known/gain",
              lambda v: ", ".join(f"{points(g['closed_form'], '')} and {points(g['found'], '')}" for g in v)),
             ("Random escalation: largest distance from the line", CHECK,
              "known/random_escalation_largest_distance_from_the_line", tiny),
             ("Saving when the router is the mix, largest over the budgets", CHECK, "saving/router_equals_mix/saving",
              lambda v: tiny(max(map(abs, v))))]
    if built(B):
        rows += [("Part B's rows against Gate 2B's stored ones, largest difference", B,
                  "largest_difference_from_gate_2b", tiny),
                 ("Resamples behind each interval", B, "resamples", integer)]
    if built(C):
        rows += [("Part C, `claude5`: the category router against Gate 2B's stored one, largest difference", C,
                  "largest_difference_from_gate_2b", tiny)]
    rows += [(f"Part C, `{results.read(file)['menu']}`: two ways to score a split, largest difference", file,
              "largest_difference_between_the_two_paths", tiny) for file in (C, CW) if built(file)]
    if built(A):
        rows += [("Part A: two ways to score a split, largest difference", A, "largest_path_difference",
                  tiny),
                 ("Evaluation tasks left out because an arm has no answer", A, "tasks/left_out", lambda v: str(len(v)))]
    rows += [("Prices, models, and accounting are as the docs say", "live/api_check_2c", "all_ok", yes)]
    return "Checks of the run and of the analysis", listing(rows), ""


def public_tests() -> Table:
    import pandas as pd

    t = pd.read_csv(results.RESULTS / "live" / "public_tests.csv")
    rows = [[f"`{arm}`", run, integer(len(g)), integer(g["ran"].sum()), integer(g["all_passed"].sum()),
             integer(g["timed_out"].sum()), pct(g["share_passed"].mean())]
            for (arm, run), g in t.groupby(["arm", "run"], sort=True)]
    return ("The public tests on the probes' code", rows_table(
        ["Arm", "Run", "Answers", "Were run", "Passed every public test", "Hit the time limit",
         "Share of public tests passed, mean"], rows),
        "`results/live/public_tests.csv`, counted here. A signal, never a grade")


# In the order of the page: (name, what it needs, builder). The report takes some of them by name.
TABLES: dict[str, tuple[tuple[str, ...], Callable[[], Table]]] = {
    "numbers": ((), numbers),
    "arms pooled": ((A,), lambda: arms("pooled")), "arms mmlu": ((A,), lambda: arms("mmlu_pro")),
    "arms code": ((A,), lambda: arms("livecodebench")), "against reference": ((A,), against_reference),
    "steps": ((A,), steps), "shadow claude5": ((A,), lambda: shadow_prices("claude5")),
    "shadow wide": ((A,), lambda: shadow_prices("wide")), "added": ((A,), added),
    "frontier wide": ((A,), lambda: frontier(A, "wide")), "frontier claude5": ((A,), lambda: frontier(A, "claude5")),
    "picks": ((A,), picks), "curse": ((A,), curse), "two samples wide": ((A,), lambda: two_samples("wide")),
    "two samples claude5": ((A,), lambda: two_samples("claude5")), "noise": ((A,), noise),
    "calibration": ((A,), calibration), "refusals": ((A,), refusals),
    "money after calibration": ((CALIBRATION,), lambda: projection(CALIBRATION)),
    "money after block 1": ((BLOCK_1,), lambda: projection(BLOCK_1)), "spend": ((A,), spend),
    "saving claude5": ((B,), lambda: saving(B, "claude5")), "saving wide": ((A,), lambda: saving(A, "wide")),
    "public tests": ((), public_tests),
    "policies": ((C,), lambda: policies(C)), "levels": ((C,), lambda: levels(C)),
    "policies mmlu": ((C,), lambda: policies(C, "mmlu_pro")),
    "policies code": ((C,), lambda: policies(C, "livecodebench")),
    "fixed price": ((C,), lambda: fixed_price(C)), "prediction": ((C,), lambda: prediction(C)),
    "reliability": ((C,), lambda: reliability(C)), "guarantee": ((C,), lambda: guarantee(C)),
    "fit shares": ((C,), lambda: fit_shares(C)), "second sample": ((C,), lambda: second_sample(C)),
    "ceiling": ((C,), lambda: ceiling(C)), "why mmlu": ((C,), lambda: why(C, "mmlu_pro")),
    "why code": ((C,), lambda: why(C, "livecodebench")), "asked twice": ((C,), lambda: asked_twice(C)),
    "policies wide": ((CW,), lambda: policies(CW)), "levels wide": ((CW,), lambda: levels(CW)),
    "policies wide mmlu": ((CW,), lambda: policies(CW, "mmlu_pro")),
    "policies wide code": ((CW,), lambda: policies(CW, "livecodebench")),
    "fixed price wide": ((CW,), lambda: fixed_price(CW)), "prediction wide": ((CW,), lambda: prediction(CW)),
    "guarantee wide": ((CW,), lambda: guarantee(CW)), "fit shares wide": ((CW,), lambda: fit_shares(CW)),
    "second sample wide": ((CW,), lambda: second_sample(CW)), "ceiling wide": ((CW,), lambda: ceiling(CW)),
    "checks": ((CHECK,), checks),
}


def for_report(name: str) -> list[str]:
    """A table without its Source column. The report names the file and the key under each table."""
    needs, build = TABLES[name]
    if not all(built(f) for f in needs):
        return ["Not built yet."]
    _, lines, source = build()
    return lines if source else without_source(lines)


def page() -> list[str]:
    """The Gate 2C part of docs/live/NUMBERS.md."""
    out = ["# Gate 2C: effort, the saving at equal quality, and escalation", "",
           "How to read it:", "",
           "- `docs/live/ANALYSIS-PLAN-2C.md` fixes the three numbers and how each is made. Part A was planned before",
           "  its answers existed. Part B on `claude5` is Gate 2B's result in other units and **was added after that",
           "  result was known**. Part C was planned before its code read an evaluation row, but **it was not a blind",
           "  test**: Gate 2B's results and three rough numbers of the reviewer were known.",
           "- `claude5` is Gate 2B's menu of five arms. `wide` adds the new Opus arms that finished.",
           "- Gains are in points of quality. A saving is a share of cost. Brackets hold a 95% interval from 1,000",
           "  resamples of the whole pipeline. Parentheses hold the 5th to 95th percentile of the 60 splits, which is",
           "  a spread and not an interval.",
           "- Budgets are shares of the mean list cost of `opus-xhigh`.", ""]
    for needs, build in TABLES.values():
        if not all(built(f) for f in needs):
            continue
        title, lines, source = build()
        out += [f"## {title}", "", *lines, ""] + ([f"Source: {source}.", ""] if source else [])
    return out


__all__ = ["TABLES", "for_report", "page", "value"]
