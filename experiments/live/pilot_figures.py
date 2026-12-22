"""The two pilot figures, built from results/live/pilot.json only.

figures/live/quality_cost.png and figures/live/token_breakdown.png, each with a CSV of the plotted data.
"""

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patheffects import withStroke
from matplotlib.text import Text
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
from matplotlib.transforms import Bbox

from tollgate import results
from tollgate.viz import style as S

FAMILY = {"mmlu_pro": "MMLU-Pro", "livecodebench": "LiveCodeBench"}
BANK = {"deepseek-v4-flash": "DeepSeek V4 Flash", "deepseek-v4-pro": "DeepSeek V4 Pro",
        "glm-5-3-flash": "GLM 5.3 Flash", "glm-5.3": "GLM 5.3", "kimi-k2.7-code": "Kimi K2.7 Code"}
MODEL = {"claude-haiku-5-5": ("Haiku 5.5", 0), "claude-sonnet-5-6": ("Sonnet 5.6", 1),
         "claude-opus-5-6": ("Opus 5.6", 2)}
PARTS = (("input_tokens", "Input", S.CONTEXT), ("thinking_tokens", "Thinking", S.SERIES[1]),
         ("visible_tokens", "Visible answer", S.SERIES[0]))


def whole_family(rows: list[dict], family: str) -> list[dict]:
    return [r for r in rows if r["family"] == family and r["difficulty"] == "all"]


def dollars(v, _=None):
    return f"${v:.4f}".rstrip("0").rstrip(".") if v < 0.01 else f"${v:g}"


def on_those(p: dict) -> str:
    """What the extra arm's sibling scores on the same few tasks. Without it, the gap between the two misleads."""
    model, extra = {a["arm"]: a["model"] for a in p["arms"]}, p["same_tasks_as_extra_arm"]
    scores: dict[str, list[str]] = {}
    for r in extra["results"]:
        if r["arm"] != extra["extra_arm"] and model[r["arm"]] == model[extra["extra_arm"]]:
            scores.setdefault(r["arm"], []).append(f"{100 * r['quality']['share']:.0f}%")
    return "".join(f" ({arm} scores {' and '.join(dict.fromkeys(s))} on them)" for arm, s in scores.items())


def quality_cost(p: dict) -> None:
    """Quality against mean cost per task. Two efforts of one model are joined if they answered the same tasks."""
    families = [f for f in FAMILY if whole_family(p["results"], f)]
    fig, axes = S.figure(len(families), size=(6.3 * len(families), 5.2), squeeze=False)
    arms, rows, panels = {a["arm"]: a for a in p["arms"]}, [], []
    for ax, family in zip(axes[0], families, strict=True):
        bank = whole_family(p["bank"], family)
        points = [("bank", BANK[r["model_id"]], r, r["cost_usd"]["mean"]) for r in bank]
        points += [("claude", r["arm"], r, r["list_cost_usd"]["mean"]) for r in whole_family(p["results"], family)]
        by_model: dict[str, list] = {}
        for kind, name, r, cost in points:
            q = r["quality"]
            index = MODEL[arms[name]["model"]][1] if kind == "claude" else None
            color = S.CONTEXT if index is None else S.SERIES[index]
            ax.plot([cost, cost], [q["low"], q["high"]], color=color, lw=1.1, alpha=0.75, zorder=2)
            S.dot(ax, cost, q["share"], color, "o" if index is None else S.MARKERS[index],
                  size=40 if index is None else 70, filled=kind == "bank" or r["run"] == "p1")
            if index is not None and r["run"] == "p1":
                by_model.setdefault(arms[name]["model"], []).append((cost, q["share"]))
            rows.append({"family": family, "kind": kind, "name": name, "tasks": r["tasks"], "mean_cost_usd": cost,
                         "quality": q["share"], "quality_low": q["low"], "quality_high": q["high"]})
        for model, ends in by_model.items():
            ends.sort()
            ax.plot(*zip(*ends, strict=True), color=S.SERIES[MODEL[model][1]], lw=1.6, zorder=3)
        panels.append((points, [ends for ends in by_model.values() if len(ends) == 2]))
        ax.set_xscale("log")
        costs = [c for *_, c in points]
        ax.set_xlim(min(costs) / 2.4, max(costs) * 2.4)
        ax.xaxis.set_major_locator(FixedLocator([1e-4, 3e-4, 1e-3, 3e-3, 0.01, 0.03, 0.1, 0.3]))
        ax.xaxis.set_major_formatter(FuncFormatter(dollars))
        ax.xaxis.set_minor_formatter(NullFormatter())
        S.percent_axis(ax)
        n = max(r["tasks"] for _, _, r, _ in points)
        ax.set_title(f"{FAMILY[family]}: {n} calibration tasks")
        ax.set_xlabel("Mean cost per task, log scale")
    axes[0][0].set_ylabel("Quality (share correct), 95% interval")
    joined = {arms[a]["model"] for a in arms} - {arms[p["same_tasks_as_extra_arm"]["extra_arm"]]["model"]}
    handles = [Line2D([], [], color=S.SERIES[i], marker=S.MARKERS[i], markeredgecolor="white", label=f"Claude {name}",
                      ls="-" if model in joined else "") for model, (name, i) in MODEL.items()]
    handles.append(Line2D([], [], ls="", color=S.CONTEXT, marker="o", markeredgecolor="white", label="Bank's models"))
    few = {r["tasks"] for r in p["results"] if r["run"] != "p1" and r["difficulty"] == "all"}
    if few:
        first = " or ".join(map(str, sorted(few)))
        handles.append(Line2D([], [], ls="", marker="^", markerfacecolor="white", markeredgecolor=S.INK_2,
                              markeredgewidth=1.4, label=f"Hollow: first {first} tasks only{on_those(p)}"))
    fig.legend(handles=handles, loc="outside lower center", ncols=len(handles))
    fig.canvas.draw()  # settles the layout, so that label positions can be compared in pixels
    for ax, (points, lines) in zip(axes[0], panels, strict=True):
        place_labels(fig, ax, points, lines)
    S.save(fig, "live/quality_cost", pd.DataFrame(rows))


# Where a label may sit, best first: offset in points, then horizontal and vertical alignment.
NEAR = [(8, 0, "left", "center"), (-8, 0, "right", "center"), (6, 7, "left", "bottom"), (6, -7, "left", "top"),
        (-6, 7, "right", "bottom"), (-6, -7, "right", "top")]
FAR = [(dx, dy, "left" if dx > 0 else "right", "bottom" if dy > 0 else "top")
       for size in (16, 28, 40) for dy in (size, -size) for dx in (12, -12)]


def place_labels(fig, ax, points, lines) -> None:
    """Name each point beside it, where the name covers the least. A name that has to move away gets a thin line."""
    renderer, frame, scale = fig.canvas.get_renderer(), ax.get_window_extent(), fig.dpi / 72
    solid, thin = [], []  # covering a marker or a name is worse than crossing a line
    for *_, r, cost in points:
        (x, y), (_, low), (_, high) = ax.transData.transform(
            [(cost, r["quality"][k]) for k in ("share", "low", "high")])
        solid.append(Bbox.from_extents(x - 5 * scale, y - 5 * scale, x + 5 * scale, y + 5 * scale))
        thin.append(Bbox.from_extents(x - scale, low, x + scale, high))
    for ends in lines:
        a, b = ax.transData.transform(ends)
        steps = [a + (b - a) * i / 40 for i in range(41)]
        thin += [Bbox.from_extents(x - scale, y - scale, x + scale, y + scale) for x, y in steps]

    def shared(box: Bbox, others: list[Bbox]) -> float:
        return sum(s.width * s.height for s in (Bbox.intersection(box, o) for o in others) if s)

    def badness(box: Bbox, dy: float) -> float:
        outside = box.width * box.height - shared(box, [frame])
        return 10 * outside + 4 * shared(box, solid) + shared(box, thin) + 6 * scale**2 * max(abs(dy) - 7, 0)

    for kind, name, r, cost in sorted(points, key=lambda p: p[0] == "bank"):  # the arms choose first
        options = []
        for dx, dy, ha, va in NEAR + FAR:
            text = ax.annotate(
                name, (cost, r["quality"]["share"]), xytext=(dx, dy), textcoords="offset points", ha=ha, va=va,
                fontsize=9.5 if kind == "bank" else 10.5, color=S.INK_2 if kind == "bank" else S.INK, zorder=6,
                path_effects=[withStroke(linewidth=2.2, foreground="white")],
                arrowprops={"arrowstyle": "-", "color": S.CONTEXT, "lw": 0.7, "shrinkA": 0, "shrinkB": 5}
                if abs(dy) > 7 else None)
            text.update_positions(renderer)
            box = Text.get_window_extent(text, renderer)  # of the name alone, without its line
            options.append((badness(box, dy), len(options), text, box))
        _, _, kept, box = min(options, key=lambda o: o[:2])
        for *_, text, _ in options:
            if text is not kept:
                text.remove()
        solid.append(box)


def token_breakdown(p: dict) -> None:
    families = [f for f in FAMILY if whole_family(p["results"], f)]
    fig, axes = S.figure(len(families), size=(6.3 * len(families), 4.2), squeeze=False, sharey=True)
    rows = []
    for ax, family in zip(axes[0], families, strict=True):
        cells = whole_family(p["results"], family)
        for y, r in enumerate(cells):
            left = 0.0
            for key, name, color in PARTS:
                mean = r[key]["mean"]
                ax.barh(y, mean, left=left, height=0.62, color=color, edgecolor="white", linewidth=1.2, zorder=3)
                left += mean
                rows.append({"family": family, "arm": r["arm"], "tasks": r["tasks"], "part": name,
                             "mean_tokens": mean})
            S.note(ax, left, y, f"{left:,.0f}", xytext=(5, 0), textcoords="offset points")
        most = max(r["tasks"] for r in cells)
        ax.set_yticks(range(len(cells)), [r["arm"] if r["tasks"] == most else f"{r['arm']}\n(first {r['tasks']} tasks)"
                                          for r in cells])
        ax.margins(x=0.14)
        ax.grid(axis="y", visible=False)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.set_title(FAMILY[family])
        ax.set_xlabel("Mean tokens per task")
    axes[0][0].invert_yaxis()
    fig.legend(handles=[Line2D([], [], ls="", marker="s", markersize=9, color=c, label=n) for _, n, c in PARTS],
               loc="outside lower center", ncols=3)
    S.save(fig, "live/token_breakdown", pd.DataFrame(rows))


def main() -> None:
    pilot = results.read("live/pilot")
    quality_cost(pilot)
    token_breakdown(pilot)
    print("wrote figures/live/quality_cost.png and figures/live/token_breakdown.png")


if __name__ == "__main__":
    main()
