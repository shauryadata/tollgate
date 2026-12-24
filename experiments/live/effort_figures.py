"""The five figures of Gate 2C, built from the results files of its three parts only.

    effort_frontier     both menus on one frontier, and what the new arms add      effort.json
    effort_steps        the price of one more right answer, step by step           effort.json
    saving              what the router saves at equal quality                     saving.json, effort.json
    escalation          the escalation router beside its controls                  escalation.json, escalation_wide.json
    escalation_why      why the probe's signals gain so little                     escalation.json

Each PNG in figures/live/ comes with a CSV of what it shows. A figure is skipped while a file it needs is not built.
"""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patheffects import withStroke
from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator, NullFormatter

from tollgate.live.config import LIVE_RESULTS
from tollgate.viz import style as S

FAMILY = {"mmlu_pro": "MMLU-Pro", "livecodebench": "LiveCodeBench"}
WORKLOAD = {"pooled": "Pooled workload", **FAMILY}
# A policy keeps the colour it has in the figures of Gates 1 and 2B.
FAMILY_ROUTER, ROUTER, ORACLE, MIX = *S.SERIES[:3], S.INK_2
REFERENCE, PROBE = "opus-xhigh", "haiku-med"
NEW_ARMS = ("opus-low", "opus-med")
HALO = {"path_effects": [withStroke(linewidth=2.6, foreground="white")], "zorder": 6}
BUDGETS = (0.10, 0.25, 0.50, 0.75, 1.00)
# The arms of one model share a colour and a marker. The lower effort of a model is dashed.
ARM = {"haiku-med": (0, "--"), "haiku-high": (0, "-"), "sonnet-low": (1, "--"), "sonnet-med": (1, "-"),
       "opus-low": (2, ":"), "opus-med": (2, "--"), "opus-xhigh": (2, "-")}
STEP = {("haiku-med", "haiku-high"): "Haiku 5.5, medium to high", ("sonnet-low", "sonnet-med"): "Sonnet 5.6, low to "
        "medium", ("opus-low", "opus-med"): "Opus 5.6, low to medium", ("opus-med", "opus-xhigh"): "Opus 5.6, medium "
        "to xhigh"}
POLICY = {"logistic": "Escalation router (logistic regression)", "boosted": "Gradient boosting",
          "levels": "Category and thinking level", "two_probes": "Two probes", "category_probe": "Category router, "
          "probe paid", "shuffled": "Signals shuffled", "random": "Escalation at random"}
KIND = {"logistic": "primary", "boosted": "secondary", "levels": "secondary", "two_probes": "secondary",
        "category_probe": "control", "shuffled": "control", "random": "control"}
# Where the name of an arm sits next to its point on the frontier: offset in points, then alignment.
BESIDE = {"haiku-med": (-8, 0, "right"), "haiku-high": (7, -10, "left"), "sonnet-low": (5, -18, "left"),
          "sonnet-med": (8, -9, "left"), "opus-low": (-8, 9, "right"), "opus-med": (0, -16, "center"),
          "opus-xhigh": (-2, 10, "center")}


def arms_in_words(menu: list[str]) -> str:
    return f"{ {5: 'five', 6: 'six', 7: 'seven'}[len(menu)]} arms"


def stored(name: str) -> dict | None:
    file = LIVE_RESULTS / f"{name}.json"
    return json.loads(file.read_text()) if file.exists() else None


def ticks(ax, values, fmt, axis="x"):
    a = ax.xaxis if axis == "x" else ax.yaxis
    a.set_major_locator(FixedLocator(values))
    a.set_major_formatter(FuncFormatter(fmt))
    a.set_minor_formatter(NullFormatter())


def share(v, _=None):
    return f"{100 * v:g}%"


def pick(rows: list[dict], **want) -> list[dict]:
    return [r for r in rows if all(r[k] == v for k, v in want.items())]


def budget_axis(ax) -> None:
    ax.set_xticks(range(len(BUDGETS)), [share(b) for b in BUDGETS])
    ax.set_xlim(-0.5, len(BUDGETS) - 0.5)
    ax.grid(axis="x", visible=False)
    ax.set_xlabel(f"Budget, as a share of {REFERENCE}'s mean cost")


def with_interval(ax, x, row: dict | None, key: str, interval: str, color, marker, scale=100.0) -> dict | None:
    """One estimate with its interval. Nothing is drawn where the number does not exist."""
    if not row or row.get(key) is None or not row.get(interval) or row[interval]["low"] is None:
        return None
    y, low, high = scale * row[key], scale * row[interval]["low"], scale * row[interval]["high"]
    ax.plot([x, x], [low, high], color=color, lw=1.5, alpha=0.8, solid_capstyle="butt", zorder=2)
    S.dot(ax, x, y, color, marker, size=62)
    return {"value": y, "low": low, "high": high}


# Part A


def effort_frontier(effort: dict) -> None:
    """Left: router and best mix of both menus, with every arm. Right: the wide menu minus `claude5` at each budget."""
    S.apply()
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(13.0, 5.3), layout="constrained", width_ratios=(1.5, 1))
    curves = {(c["menu"], c["router"]): c for c in pick(effort["curves"], workload="pooled")}
    rows = []
    for menu, style in (("claude5", (0, (4, 2.2))), ("wide", "-")):
        arms = arms_in_words(effort["menus"][menu])
        c = curves[menu, "category"]
        grid = np.array(c["grid"], float)
        for label, values, color, width in ((f"Category router, {arms}", c["mean"], ROUTER, 2.3),
                                            (f"Best mix of single arms, {arms}", c["mix"], MIX, 1.6)):
            y = np.array([np.nan if v is None else v for v in values], float)
            ax.plot(grid, y, color=color, ls=style, lw=width, label=label, zorder=3 if menu == "wide" else 4)
            rows += [{"panel": "frontier", "series": label, "cost_share_of_reference": g, "quality": v}
                     for g, v in zip(grid, y, strict=True)]
    for a in pick(effort["arms"], workload="pooled"):
        new = a["arm"] in NEW_ARMS
        x, y = a["cost_share_of_reference"], a["quality"]["share"]
        S.dot(ax, x, y, FAMILY_ROUTER if new else S.CONTEXT, "D" if new else "o", size=56 if new else 46, zorder=5)
        dx, dy, ha = BESIDE[a["arm"]]
        S.note(ax, x, y, a["arm"], xytext=(dx, dy), textcoords="offset points", ha=ha, fontsize=10, **HALO)
        rows.append({"panel": "frontier", "series": f"single arm: {a['arm']}", "cost_share_of_reference": x,
                     "quality": y})
    ax.set_xscale("log")
    ax.set_xlim(0.016, 1.35)
    ticks(ax, [0.02, 0.05, 0.10, 0.25, 0.50, 1.0], share)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=9, steps=[1, 2, 5, 10]))
    S.percent_axis(ax)
    ax.set_xlabel(f"Mean list cost per task, as a share of {REFERENCE}'s (log scale)")
    ax.set_ylabel("Quality (share correct) on held-out tasks")
    ax.set_title("Pooled workload: Gate 2B's five arms, and the same with Opus at lower effort")
    handles, labels = ax.get_legend_handles_labels()
    handles += [Line2D([], [], ls="", marker="o", color=S.CONTEXT, markeredgecolor="white", markersize=8),
                Line2D([], [], ls="", marker="D", color=FAMILY_ROUTER, markeredgecolor="white", markersize=8)]
    labels += ["Arm of Gate 2B", "New Opus arm"]
    ax.legend(handles, labels, loc="lower right", fontsize=10, handlelength=3.0)

    added = pick(effort["menu_difference"], workload="pooled")
    series = (("mix", "Best mix of single arms", MIX, "^", -0.2), ("category", "Category router", ROUTER, "o", 0.0),
              ("family", "Family router", FAMILY_ROUTER, "s", 0.2))
    for name, label, color, marker, shift in series:
        for i, budget in enumerate(BUDGETS):
            row = next(iter(pick(added, budget=budget)), None)
            drawn = with_interval(bx, i + shift, row, f"{name}_difference", f"{name}_interval", color, marker)
            if drawn:
                rows.append({"panel": "wide minus claude5", "series": label, "budget": budget, "points": drawn[
                    "value"], "low": drawn["low"], "high": drawn["high"]})
    bx.axhline(0, color=S.INK_2, lw=1.0, zorder=1)
    budget_axis(bx)
    bx.set_ylabel("Quality with the new arms minus without, points")
    bx.set_title("What the new arms add at equal budget")
    bx.legend(handles=[Line2D([], [], ls="", marker=m, color=c, markeredgecolor="white", markersize=8, label=label)
                       for _, label, c, m, _ in series], loc="best", fontsize=10)
    S.save(fig, "live/effort_frontier", pd.DataFrame(rows))


def effort_steps(effort: dict) -> None:
    """What one more right answer costs if every task takes an effort step, beside what the router pays for one at
    the margin of each budget. A step is worth taking at a budget if it lies left of that budget's price."""
    S.apply()
    fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.9), layout="constrained", sharey=True)
    names = [k for k in STEP if pick(effort["steps"], **{"from": k[0], "to": k[1]})]
    low, high, rows, lines = 5e-4, 60.0, [], 1
    for ax, workload in zip(axes, WORKLOAD, strict=True):
        prices = [p for p in pick(effort["shadow_prices"]["wide"], workload=workload)
                  if p["feasible"] and p.get("usd_per_extra_right_answer")]
        top, last = len(names), []  # last: the price of the latest label on each line of labels
        for p in sorted(prices, key=lambda p: p["usd_per_extra_right_answer"]):
            x = p["usd_per_extra_right_answer"]
            # A label takes the lowest line on which the label before it is a label's width away.
            line = next((n for n, before in enumerate(last) if x > 4 * before), len(last))
            last[line:line + 1] = [x]
            lines = max(lines, len(last))
            ax.plot([x, x], [-0.5, top], color=S.GRID, lw=1.2, zorder=1)
            S.dot(ax, x, top, ROUTER, "o", size=58)
            S.note(ax, x, top, share(p["budget"]), xytext=(0, 11 + 12 * line), textcoords="offset points",
                   ha="center", fontsize=9.5, **HALO)
            rows.append({"workload": workload, "row": "router at the margin", "budget": p["budget"],
                         "usd_per_extra_right_answer": x})
        for i, key in enumerate(names):
            r = pick(effort["steps"], workload=workload, **{"from": key[0], "to": key[1]})[0]
            y, added, d, color = top - 1 - i, r["added_cost_usd"], r["difference"], S.SERIES[ARM[key[1]][0]]
            price, least, most = r["usd_per_extra_right_answer"], None, None
            if added > 0 and r["interval"]["high"] > 0:
                least = added / r["interval"]["high"]
                most = added / r["interval"]["low"] if r["interval"]["low"] > 0 else None
                ax.plot([max(least, low), min(most or high, high)], [y, y], color=color, lw=1.6, alpha=0.8,
                        solid_capstyle="butt", zorder=2)
                if most is None or most > high:  # the interval of the gain reaches zero: no price is too high
                    ax.annotate("", (high, y), (high / 1.9, y), arrowprops={"arrowstyle": "->", "color": color,
                                                                           "lw": 1.6}, zorder=2)
            if price:
                S.dot(ax, min(max(price, low), high), y, color, S.MARKERS[ARM[key[1]][0]], size=64)
            text = (f"{100 * d:+.1f} points for {r['cost_ratio']:.2f}x the cost" if added > 0 else
                    f"{100 * d:+.1f} points, and it costs less")
            S.note(ax, low * 1.25, y + 0.3, text, fontsize=9.5, ha="left", **HALO)
            rows.append({"workload": workload, "row": STEP[key], "difference_points": 100 * d,
                         "cost_ratio": r["cost_ratio"], "added_cost_usd": added, "usd_per_extra_right_answer": price,
                         "least": least, "most": most})
        ax.set_xscale("log")
        ax.set_xlim(low, high)
        ticks(ax, [0.001, 0.01, 0.1, 1, 10], lambda v, _: f"${v:g}")
        ax.grid(axis="y", visible=False)
        ax.set_title(WORKLOAD[workload])
        ax.set_xlabel("Dollars for one more right answer (log scale)")
    axes[0].set_ylim(-0.6, len(names) + 0.4 + 0.3 * lines)
    axes[0].set_yticks(range(len(names) + 1), [*[STEP[k] for k in reversed(names)],
                                               "Router at the margin,\nby budget"])
    axes[0].tick_params(axis="y", length=0)
    fig.suptitle("The price of one more right answer: an effort step for every task, against routing",
                 x=0.01, ha="left", fontsize=13, fontweight="bold")
    S.save(fig, "live/effort_steps", pd.DataFrame(rows))


# Part B


def saving(first: dict, effort: dict | None) -> None:
    """The saving at equal quality at each budget, pooled. One panel per menu."""
    menus = [("claude5", first["rows"], "Gate 2B's five arms")]
    if effort and len(effort["menus"]["wide"]) > len(effort["menus"]["claude5"]):
        menus.append(("wide", pick(effort["frontiers"], menu="wide"),
                      f"With Opus at lower effort, {arms_in_words(effort['menus']['wide'])}"))
    S.apply()
    fig, axes = plt.subplots(1, len(menus), figsize=(6.6 * len(menus), 4.9), layout="constrained", sharey=True,
                             squeeze=False)
    series, rows = (("category", "Category router", ROUTER, "o", -0.09), ("family", "Family router", FAMILY_ROUTER,
                                                                         "s", 0.09)), []
    for ax, (menu, table, title) in zip(axes[0], menus, strict=True):
        for router, _, color, marker, shift in series:
            for i, budget in enumerate(BUDGETS):
                row = next(iter(pick(table, workload="pooled", router=router, budget=budget)), None)
                drawn = with_interval(ax, i + shift, row, "saving", "saving_interval", color, marker)
                if not drawn:
                    continue
                reached = row["mix_reaches_in_splits"]
                if reached < row["splits"]:
                    S.note(ax, i + shift, drawn["low"], f"{reached} of {row['splits']}", xytext=(0, -9),
                           textcoords="offset points", ha="center", fontsize=9, **HALO)
                rows.append({"menu": menu, "router": router, "budget": budget, "saving_percent": drawn["value"],
                             "low": drawn["low"], "high": drawn["high"], "mix_needs_share": row["mix_needs"],
                             "mix_reaches_in_splits": reached, "splits": row["splits"]})
        ax.axhline(0, color=S.INK_2, lw=1.0, zorder=1)
        budget_axis(ax)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
        ax.set_title(f"{title}: pooled workload")
    axes[0][0].set_ylabel("Cost saved against the best mix\nat the router's quality, 95% interval")
    fig.legend(handles=[Line2D([], [], ls="", marker=m, color=c, markeredgecolor="white", markersize=8, label=label)
                        for _, label, c, m, _ in series], loc="outside lower center", ncols=2)
    S.save(fig, "live/saving", pd.DataFrame(rows))


# Part C


def escalation(first: dict, wide: dict | None) -> None:
    """Every policy of part C against the category router, at 25% and at 50%. Only the primary has an interval."""
    S.apply()
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.0), layout="constrained", sharey=True)
    menus = [("claude5", first, True)] + ([("wide", wide, False)] if wide else [])
    color = {"primary": ROUTER, "secondary": FAMILY_ROUTER, "control": S.CONTEXT}
    marker = {"primary": "o", "secondary": "s", "control": "^"}
    rows, top = [], len(POLICY) - 1
    for ax, budget in zip(axes, (0.25, 0.50), strict=True):
        for i, name in enumerate(POLICY):
            for menu, found, filled in menus:
                r = next(iter(pick(found["policies"], workload="pooled", policy=name, budget=budget)), None)
                y = top - i + (0.16 if filled else -0.16) * (len(menus) - 1)
                if not r or not r["feasible"]:
                    if filled:
                        S.note(ax, 0, y, "budget cannot be met", xytext=(6, 0), textcoords="offset points",
                               fontsize=9.5, **HALO)
                    continue
                gain, kind = r["gain_over_category"], KIND[name]
                band = r.get("gain_over_category_interval")
                low, high = (band["low"], band["high"]) if band else (gain["p5"], gain["p95"])
                ax.plot([100 * low, 100 * high], [y, y], color=color[kind], lw=2.0 if band else 1.2,
                        alpha=0.85 if band else 0.6, solid_capstyle="butt", zorder=2)
                S.dot(ax, 100 * gain["mean"], y, color[kind], marker[kind], size=64, filled=filled)
                rows.append({"menu": menu, "budget": budget, "policy": name, "kind": kind,
                             "gain_over_category_points": 100 * gain["mean"], "low": 100 * low, "high": 100 * high,
                             "band": "95% bootstrap interval" if band else "middle 90% of 60 splits"})
        ax.axvline(0, color=S.INK_2, lw=1.0, zorder=1)
        ax.set_ylim(-0.7, top + 0.7)
        ax.grid(axis="y", visible=False)
        ax.set_title(f"Budget: {share(budget)} of {REFERENCE}'s cost")
        ax.set_xlabel("Quality minus the category router's, points")
    axes[0].set_yticks(range(len(POLICY)), list(reversed(POLICY.values())))
    axes[0].tick_params(axis="y", length=0)
    handles = [Line2D([], [], color=color["primary"], marker="o", markeredgecolor="white", markersize=8, lw=2.0,
                      label="Primary, 95% bootstrap interval"),
               Line2D([], [], color=color["secondary"], marker="s", markeredgecolor="white", markersize=8, lw=1.2,
                      label="Secondary, middle 90% of 60 splits"),
               Line2D([], [], color=color["control"], marker="^", markeredgecolor="white", markersize=8, lw=1.2,
                      label="Control, middle 90% of 60 splits")]
    if len(menus) > 1:
        handles += [Line2D([], [], ls="", marker="o", color=S.INK_2, markeredgecolor="white", markersize=8,
                           label="Five arms"),
                    Line2D([], [], ls="", marker="o", markerfacecolor="white", markeredgecolor=S.INK_2, markersize=8,
                           label=arms_in_words(wide["options"]).capitalize())]
    fig.legend(handles=handles, loc="outside lower center", ncols=len(handles), fontsize=10.5)
    fig.suptitle("Escalating from haiku-med on its own signals, against the category router: pooled workload",
                 x=0.01, ha="left", fontsize=13, fontweight="bold")
    S.save(fig, "live/escalation", pd.DataFrame(rows))


def escalation_why(first: dict) -> None:
    """Tasks in tenths of the probe's thinking length. Where the probe is wrong more often, the strong arm also
    costs more, so a dollar of escalation buys about as much in every tenth."""
    S.apply()
    fig, axes = plt.subplots(2, 3, figsize=(14.2, 8.2), layout="constrained", sharex=True)
    table, rows = first["by_thinking"], []
    arms = [a for a in first["options"] if a in ARM]
    columns = (("quality", "Share correct", lambda r: r["quality"]),
               ("cost_against_own_mean", "Cost, against the arm's own mean", lambda r: r["cost_against_own_mean"]),
               ("points_per_dollar", "Points per dollar of escalating to another model",
                lambda r: r["points_per_dollar"]))
    for i, family in enumerate(FAMILY):
        for j, (key, label, value) in enumerate(columns):
            ax = axes[i][j]
            for arm in arms:
                mine = sorted(pick(table, family=family, arm=arm), key=lambda r: r["tenth"])
                # An arm of the probe's own model costs about what the probe costs. Its ratio divides by almost
                # nothing and swings off any scale, so the panel leaves it out. The CSV holds it.
                if key == "points_per_dollar" and ARM[arm][0] == ARM[PROBE][0]:
                    continue
                index, style = ARM[arm]
                ax.plot([r["tenth"] for r in mine], [value(r) for r in mine], color=S.SERIES[index], ls=style,
                        marker=S.MARKERS[index], markersize=5.5, markeredgecolor="white", lw=1.9, label=arm, zorder=3)
            if key == "quality":
                S.percent_axis(ax)
            elif key == "cost_against_own_mean":
                ax.axhline(1, color=S.INK_2, lw=1.0, zorder=1)
                ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}x"))
            else:
                ax.axhline(0, color=S.INK_2, lw=1.0, zorder=1)
                ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
            ax.set_title(f"{FAMILY[family]}: {label.lower()}" if j else f"{FAMILY[family]}: share correct")
            ax.set_xticks(range(1, 11))
        rows += [{"family": family, "tenth": r["tenth"], "tasks": r["tasks"], "arm": r["arm"],
                  "thinking_tokens_from": r["thinking_from"], "thinking_tokens_to": r["thinking_to"],
                  "quality": r["quality"], "cost_against_own_mean": r["cost_against_own_mean"],
                  "points_per_dollar": r["points_per_dollar"]} for r in pick(table, family=family)
                 if r["arm"] in arms]
    axes[1][1].set_xlabel(f"Tenth of the family's tasks by {PROBE}'s thinking tokens, shortest first")
    fig.legend(handles=[Line2D([], [], color=S.SERIES[ARM[a][0]], ls=ARM[a][1], marker=S.MARKERS[ARM[a][0]],
                               markeredgecolor="white", label=a) for a in arms],
               loc="outside lower center", ncols=len(arms), handlelength=3.2)
    S.save(fig, "live/escalation_why", pd.DataFrame(rows))


def main() -> None:
    effort, first, c5, wide = (stored(n) for n in ("effort", "saving", "escalation", "escalation_wide"))
    jobs = ((effort_frontier, effort and (effort,)), (effort_steps, effort and (effort,)),
            (saving, first and (first, effort)), (escalation, c5 and (c5, wide)), (escalation_why, c5 and (c5,)))
    for draw, inputs in jobs:
        if inputs:
            draw(*inputs)
            print(f"wrote figures/live/{draw.__name__}.png")
        else:
            print(f"skipped {draw.__name__}: its results file is not built yet")


if __name__ == "__main__":
    main()
