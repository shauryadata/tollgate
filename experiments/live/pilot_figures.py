"""The two pilot figures, built from results/live/pilot.json only.

figures/live/quality_cost.png and figures/live/token_breakdown.png, each with a CSV of the plotted data.
"""

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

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


def quality_cost(p: dict) -> None:
    """Quality against mean cost per task. Two efforts of one model are joined by a line."""
    families = [f for f in FAMILY if whole_family(p["results"], f)]
    fig, axes = S.figure(len(families), size=(6.3 * len(families), 5.2), squeeze=False)
    arms, rows = {a["arm"]: a for a in p["arms"]}, []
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
            if index is not None:
                by_model.setdefault(arms[name]["model"], []).append((cost, q["share"]))
            rows.append({"family": family, "kind": kind, "name": name, "tasks": r["tasks"], "mean_cost_usd": cost,
                         "quality": q["share"], "quality_low": q["low"], "quality_high": q["high"]})
        for model, ends in by_model.items():
            ends.sort()
            ax.plot(*zip(*ends, strict=True), color=S.SERIES[MODEL[model][1]], lw=1.6, zorder=3)
        label(ax, points)
        ax.set_xscale("log")
        costs = [c for *_, c in points]
        ax.set_xlim(min(costs) / 1.8, max(costs) * 2.4)
        ax.xaxis.set_major_locator(FixedLocator([1e-4, 3e-4, 1e-3, 3e-3, 0.01, 0.03, 0.1, 0.3]))
        ax.xaxis.set_major_formatter(FuncFormatter(dollars))
        ax.xaxis.set_minor_formatter(NullFormatter())
        S.percent_axis(ax)
        n = max(r["tasks"] for _, _, r, _ in points)
        ax.set_title(f"{FAMILY[family]}: {n} calibration tasks")
        ax.set_xlabel("Mean cost per task, log scale")
    axes[0][0].set_ylabel("Quality (share correct), 95% interval")
    handles = [Line2D([], [], color=S.SERIES[i], marker=S.MARKERS[i], markeredgecolor="white", label=f"Claude {name}")
               for name, i in MODEL.values()]
    handles.append(Line2D([], [], ls="", color=S.CONTEXT, marker="o", markeredgecolor="white", label="Bank's models"))
    fig.legend(handles=handles, loc="outside lower center", ncols=4)
    S.save(fig, "live/quality_cost", pd.DataFrame(rows))


def label(ax, points) -> None:
    """Name each point beside it. Points in one family are spread over a log axis, so a fixed side works."""
    for kind, name, r, cost in points:
        S.note(ax, cost, r["quality"]["share"], name, xytext=(8, 0), textcoords="offset points",
               fontsize=9.5 if kind == "bank" else 10.5, color=S.INK_2 if kind == "bank" else S.INK)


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
        ax.set_yticks(range(len(cells)), [r["arm"] for r in cells])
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
