"""The six figures of Gate 2B, built from results/live/evaluation.json and results/live/routing.json only.

Each PNG in figures/live/ comes with a CSV of what it shows.
"""

import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.patheffects import withStroke
from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator, NullFormatter

from tollgate import results
from tollgate.viz import style as S

FAMILY = {"mmlu_pro": "MMLU-Pro", "livecodebench": "LiveCodeBench"}
WORKLOAD = {"pooled": "Pooled workload", **FAMILY}
MODEL = {"claude-haiku-5-5": ("Haiku 5.5", 0), "claude-sonnet-5-6": ("Sonnet 5.6", 1),
         "claude-opus-5-6": ("Opus 5.6", 2)}
# A policy keeps the colour it has in Gate 1's figures.
FAMILY_ROUTER, ROUTER, ORACLE, MIX = *S.SERIES[:3], S.INK_2
REFERENCE = "opus-xhigh"
HALO = {"path_effects": [withStroke(linewidth=2.6, foreground="white")], "zorder": 6}  # a name may cross a line
# Where the name of an arm sits next to its point: offset in points, then alignment.
BESIDE = {"haiku-med": (-8, 0, "right"), "haiku-high": (7, -10, "left"),
          "sonnet-low": (-7, 9, "right"), "sonnet-med": (8, -9, "left"), "opus-xhigh": (-2, 10, "center")}
# Where that place is taken by a line in one panel.
ELSEWHERE = {("pooled", "sonnet-low"): (5, -20, "left"), ("livecodebench", "haiku-high"): (-7, 8, "right")}


def ticks(ax, values, fmt, axis="x"):
    a = ax.xaxis if axis == "x" else ax.yaxis
    a.set_major_locator(FixedLocator(values))
    a.set_major_formatter(FuncFormatter(fmt))
    a.set_minor_formatter(NullFormatter())


def share(v, _=None):
    return f"{100 * v:g}%"


def quality_axis(ax) -> None:
    """Whole percents only. A tick at 97.5% would be printed as 98%."""
    ax.yaxis.set_major_locator(MaxNLocator(nbins=9, steps=[1, 2, 5, 10]))
    S.percent_axis(ax)


def pick(rows: list[dict], **want) -> list[dict]:
    return [r for r in rows if all(r[k] == v for k, v in want.items())]


def frontier_panel(ax, routing: dict, evaluation: dict, workload: str) -> list[dict]:
    """Single arms, their best mix, the category router with its band, and the oracle."""
    curves = {c["router"]: c for c in pick(routing["curves"], workload=workload, protocol="60_splits")}
    router, oracle, rows = curves["category"], curves["oracle"], []
    grid = np.array(router["grid"], float)
    lines = (("Oracle: hindsight on each task", oracle["mean"], ORACLE, 1.8),
             ("Category router", router["mean"], ROUTER, 2.4), ("Best mix of single arms", router["mix"], MIX, 1.6))
    for label, values, color, width in lines:
        y = np.array(values, float)
        ax.plot(grid, y, color=color, lw=width, label=label, zorder=3)
        rows += [{"workload": workload, "series": label, "cost_share_of_reference": g, "quality": v}
                 for g, v in zip(grid, y, strict=True)]
    low, high = (np.array(router[k], float) for k in ("p5", "p95"))
    ax.fill_between(grid, low, high, color=ROUTER, alpha=0.14, lw=0, zorder=1)
    rows += [{"workload": workload, "series": f"Category router, {name}", "cost_share_of_reference": g, "quality": v}
             for name, band in (("5th percentile of splits", low), ("95th percentile of splits", high))
             for g, v in zip(grid, band, strict=True)]
    for a in pick(evaluation["single_arms"], workload=workload):
        if a["option"] in BESIDE:
            x, y = a["cost_share_of_reference"], a["quality"]["share"]
            S.dot(ax, x, y, S.CONTEXT, size=46, zorder=5)
            dx, dy, ha = ELSEWHERE.get((workload, a["option"]), BESIDE[a["option"]])
            S.note(ax, x, y, a["option"], xytext=(dx, dy), textcoords="offset points", ha=ha, fontsize=10, **HALO)
            rows.append({"workload": workload, "series": f"single arm: {a['option']}", "cost_share_of_reference": x,
                         "quality": y})
    ax.set_xscale("log")
    ax.set_xlim(0.016, 1.35)
    ticks(ax, [0.02, 0.05, 0.10, 0.25, 0.50, 1.0], share)
    quality_axis(ax)
    ax.set_xlabel(f"Mean list cost per task, as a share of {REFERENCE}'s (log scale)")
    return rows


def frontier_legend(fig, ax, routing) -> None:
    handles, labels = ax.get_legend_handles_labels()
    handles += [Patch(facecolor=ROUTER, alpha=0.14, lw=0),
                Line2D([], [], ls="", marker="o", color=S.CONTEXT, markeredgecolor="white", markersize=8)]
    labels += ["Router, middle 90% of 60 splits", "Single arm"]
    fig.legend(handles, labels, loc="outside lower center", ncols=len(labels) if len(fig.axes) > 1 else 3)


def frontier_pooled(evaluation: dict, routing: dict) -> None:
    fig, ax = S.figure(size=(8.6, 5.4))
    rows = frontier_panel(ax, routing, evaluation, "pooled")
    head = routing["headline"]["at_25pct"]
    gain, i = head["gain"], head["gain_interval"]
    ax.plot([0.25, 0.25], [head["mix"], head["quality"]], color=S.INK, lw=1.6, solid_capstyle="butt", zorder=4)
    S.note(ax, 0.25, head["mix"], f"at 25%: {100 * gain:+.1f} points\n[{100 * i['low']:.1f}, {100 * i['high']:.1f}]",
           xytext=(6, -27), textcoords="offset points", va="top", color=S.INK, **HALO)
    ax.set_ylabel("Quality (share correct) on held-out tasks")
    ax.set_title("Pooled workload: router against the best mix, five Claude arms")
    frontier_legend(fig, ax, routing)
    S.save(fig, "live/frontier_pooled", pd.DataFrame(rows))


def frontier_by_family(evaluation: dict, routing: dict) -> None:
    fig, axes = S.figure(2, size=(12.6, 5.2))
    rows = []
    for ax, family in zip(axes, FAMILY, strict=True):
        rows += frontier_panel(ax, routing, evaluation, family)
        ax.set_title(f"{FAMILY[family]}: {evaluation['tasks']['in_every_table'][family]:,} evaluation tasks")
    axes[0].set_ylabel("Quality (share correct) on held-out tasks")
    frontier_legend(fig, axes[0], routing)
    S.save(fig, "live/frontier_by_family", pd.DataFrame(rows))


def effort(evaluation: dict, routing: dict) -> None:
    """The arms of one model joined by a line. All of them answered the same tasks."""
    fig, axes = S.figure(2, size=(12.6, 4.9))
    rows = []
    for ax, family in zip(axes, FAMILY, strict=True):
        arms = {a["option"]: a for a in pick(evaluation["single_arms"], workload=family) if a["option"] in BESIDE}
        for model, (_, index) in MODEL.items():
            mine = [arms[a] for a, m in routing["arms"].items() if m == model]
            x, y = ([a["cost_usd"] for a in mine], [a["quality"]["share"] for a in mine])
            ax.plot(x, y, color=S.SERIES[index], lw=1.8, zorder=3)
            for a in mine:
                q = a["quality"]
                ax.plot([a["cost_usd"]] * 2, [q["low"], q["high"]], color=S.SERIES[index], lw=1.1, alpha=0.7, zorder=2)
                S.dot(ax, a["cost_usd"], q["share"], S.SERIES[index], S.MARKERS[index], size=70)
                left = a is mine[0] and len(mine) > 1  # the cheaper arm of a model
                S.note(ax, a["cost_usd"], q["share"], a["option"], xytext=(-9 if left else 9, 0),
                       textcoords="offset points", ha="right" if left else "left", color=S.INK, **HALO)
                rows.append({"family": family, "model": model, "arm": a["option"], "mean_cost_usd": a["cost_usd"],
                             "quality": q["share"], "quality_low": q["low"], "quality_high": q["high"]})
        ax.set_xscale("log")
        costs = [r["mean_cost_usd"] for r in rows if r["family"] == family]
        ax.set_xlim(min(costs) / 2.4, max(costs) * 3.2)
        ticks(ax, [3e-4, 1e-3, 3e-3, 0.01, 0.03], lambda v, _: f"${v:g}")
        quality_axis(ax)
        ax.set_xlabel("Mean list cost per task, log scale")
        n = evaluation["tasks"]["in_every_table"][family]
        ax.set_title(f"{FAMILY[family]}: {n:,} tasks, the same for every arm")
    axes[0].set_ylabel("Quality (share correct), 95% interval")
    fig.legend(handles=[Line2D([], [], color=S.SERIES[i], marker=S.MARKERS[i], markeredgecolor="white",
                               label=f"Claude {name}") for name, i in MODEL.values()],
               loc="outside lower center", ncols=3)
    S.save(fig, "live/effort", pd.DataFrame(rows))


def category_heatmap(evaluation: dict, routing: dict) -> None:
    """Quality of every arm in each category, and which arm gets the largest part of it from the router at 25%."""
    table = pd.DataFrame([{"category": r["category"], "arm": r["arm"], "tasks": r["tasks"],
                           "quality": r["quality"]["share"], "mean_cost_usd": r["cost_usd"]}
                          for r in evaluation["by_category"]])
    order, arms = table["category"].drop_duplicates().tolist(), list(routing["arms"])
    grid = table.pivot(index="category", columns="arm", values="quality").loc[order, arms]
    tasks = table.drop_duplicates("category").set_index("category")["tasks"]
    chosen = {p["category"]: p for p in pick(routing["picks"], budget=0.25)}
    fig, ax = S.figure(size=(8.8, 8.4))
    low = np.floor(20 * grid.to_numpy().min()) / 20
    colors = LinearSegmentedColormap.from_list("one hue", ["#f3f8fc", "#8fc0e2", S.SERIES[0], "#003f66"])
    image = ax.imshow(grid, cmap=colors, vmin=low, vmax=1.0, aspect="auto")
    for i, category in enumerate(order):
        for j in range(len(arms)):
            v = grid.iat[i, j]
            dark = (v - low) / (1 - low) > 0.55
            ax.text(j, i, f"{100 * v:.0f}", ha="center", va="center", fontsize=10.5,
                    color="white" if dark else S.INK)
        if category in chosen:
            j = arms.index(chosen[category]["arm"])
            ax.add_patch(Rectangle((j - 0.46, i - 0.40), 0.92, 0.80, fill=False, edgecolor=ROUTER, lw=2.0))
    ax.set_xticks(range(len(arms)), arms)
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(order)), [f"{c.split(':')[1]}  ({tasks[c]})" for c in order])
    ax.tick_params(length=0)
    ax.grid(False)
    for side in ax.spines.values():
        side.set_visible(False)
    split = sum(c.startswith("mmlu_pro") for c in order) - 0.5
    ax.axhline(split, color="white", lw=4)
    ax.set_title("Quality in % by category (tasks): 14 of MMLU-Pro, then 3 levels of LiveCodeBench", pad=30)
    bar = fig.colorbar(image, ax=ax, shrink=0.5, pad=0.02)
    bar.outline.set_visible(False)
    S.percent_axis(bar.ax)
    fig.legend(handles=[Patch(fill=False, edgecolor=ROUTER, lw=2,
                              label="Gets the largest part of the category at 25% of the reference's cost")],
               loc="outside lower center")
    table["router_pick_at_25pct"] = [chosen.get(c, {}).get("arm") == a
                                     for c, a in zip(table["category"], table["arm"], strict=True)]
    S.save(fig, "live/category_heatmap", table)


def learning_curve(evaluation: dict, routing: dict) -> None:
    fig, ax = S.figure(size=(8.4, 5.0))
    rows = []
    for shift, router, label, color, marker in ((0.97, "category", "Category router", ROUTER, "o"),
                                                (1.03, "family", "Family router", FAMILY_ROUTER, "s")):
        mine = pick(routing["learning_curve"], router=router, budget=0.25)
        x = np.array([r["fitted_tasks"] for r in mine], float) * shift
        y, low, high = (100 * np.array(v, float) for v in (
            [r["gain"]["mean"] for r in mine], [r["interval"]["low"] for r in mine],
            [r["interval"]["high"] for r in mine]))
        ax.vlines(x, low, high, color=color, lw=1.4, alpha=0.75, zorder=2)
        ax.plot(x, y, color=color, marker=marker, markeredgecolor="white", label=label, zorder=3)
        rows += [{"router": router, "fit_share": r["share"], "fitted_tasks": r["fitted_tasks"], "budget": r["budget"],
                  "gain_points": a, "low": b, "high": c} for r, a, b, c in zip(mine, y, low, high, strict=True)]
    ax.axhline(0, color=S.INK_2, lw=1.0, zorder=1)
    ax.set_xscale("log")
    points = pick(routing["learning_curve"], router="category", budget=0.25)
    ticks(ax, [r["fitted_tasks"] for r in points], lambda v, _: next(
        f"{r['fitted_tasks']:,}\n({100 * r['share']:g}%)" for r in points if r["fitted_tasks"] == v))
    ax.set_xlabel("Graded tasks the router is fitted on (share of all evaluation tasks), log scale")
    ax.set_ylabel("Gain over the best mix, points, 95% interval")
    ax.set_title("How many graded tasks a router needs: pooled workload, 25% budget")
    fig.legend(loc="outside lower center", ncols=2)
    S.save(fig, "live/learning_curve", pd.DataFrame(rows))


def oracle_two_samples(evaluation: dict, routing: dict) -> None:
    fig, ax = S.figure(size=(8.6, 5.2))
    mine = [r for r in pick(routing["two_samples"]["rows"], workload="pooled") if r["feasible"]]
    lines = (("oracle", "first", "Oracle, scored on the answers it was built on", ORACLE, "--", "o"),
             ("oracle", "second", "The same oracle, scored on second answers", ORACLE, "-", "o"),
             ("category", "second", "Category router, scored on second answers", ROUTER, "-", "s"),
             ("mix", "second", "Best mix, scored on second answers", MIX, "-", "^"))
    rows = []
    for policy, scored, label, color, style, marker in lines:
        r = pick(mine, policy=policy)
        x, y = [v["budget"] for v in r], [v[scored] for v in r]
        face = {"markerfacecolor": "white", "markeredgecolor": color} if style == "--" else {"markeredgecolor": "white"}
        ax.plot(x, y, color=color, ls=style, marker=marker, label=label, lw=2.2 if policy != "mix" else 1.6, zorder=3,
                **face)
        rows += [{"policy": policy, "scored_on": scored, "budget": a, "quality": b} for a, b in zip(x, y, strict=True)]
    ax.set_xscale("log")
    ticks(ax, sorted({r["budget"] for r in mine}), share)
    quality_axis(ax)
    ax.set_xlabel(f"Budget, as a share of {REFERENCE}'s mean cost (log scale)")
    ax.set_ylabel("Quality (share correct)")
    n = routing["two_samples"]["tasks"]
    ax.set_title(f"The oracle's luck: {n['cal'] + n['eval']:,} tasks that every arm answered twice")
    fig.legend(loc="outside lower center", ncols=2, fontsize=10.5, handlelength=3.4)
    S.save(fig, "live/oracle_two_samples", pd.DataFrame(rows))


FIGURES = (frontier_pooled, frontier_by_family, effort, category_heatmap, learning_curve, oracle_two_samples)


def main() -> None:
    evaluation, routing = results.read("live/evaluation"), results.read("live/routing")
    for draw in FIGURES:
        draw(evaluation, routing)
    print(f"wrote {len(FIGURES)} figures to figures/live")


if __name__ == "__main__":
    main()
