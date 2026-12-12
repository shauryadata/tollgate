"""Step 6: the ten figures for the deck, built from the results files only.

Each figure is figures/figN_<name>.png (300 dpi) with the plotted data in figures/figN_<name>.csv.
"""

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

from tollgate import results
from tollgate.viz import style as S

SHORT = {"gpt-4-1106-preview": "GPT-4", "gpt-3.5-turbo-1106": "GPT-3.5", "mixtral-8x7b-chat": "Mixtral 8x7B",
         "mistral-7b-chat": "Mistral 7B", "Yi-34B-Chat": "Yi 34B", "WizardLM-13B-V1.2": "WizardLM 13B",
         "claude-instant-v1": "Claude Instant", "claude-v1": "Claude 1", "claude-v2": "Claude 2",
         "llama-2-70b-chat": "Llama 2 70B", "code-llama-instruct-34b-chat": "Code Llama 34B",
         "deepseek-v4-flash": "DeepSeek V4 Flash", "deepseek-v4-pro": "DeepSeek V4 Pro",
         "glm-5-3-flash": "GLM 5.3 Flash", "glm-5.3": "GLM 5.3", "kimi-k2.7-code": "Kimi K2.7 Code"}
# An entity keeps its colour in every figure.
COLOR = {"task-mean": S.SERIES[0], "family": S.SERIES[0], "ridge text+task": S.SERIES[1], "category": S.SERIES[1],
         "oracle": S.SERIES[2]}
# Budget levels are ordered, so they take one blue ramp, light to dark (validated with --ordinal).
BUDGET_RAMP = ("#6aabf1", "#2370cd", "#0e3d7e")


def ticks(ax, values, fmt, axis="x"):
    a = ax.xaxis if axis == "x" else ax.yaxis
    a.set_major_locator(FixedLocator(values))
    a.set_major_formatter(FuncFormatter(fmt))
    a.set_minor_formatter(NullFormatter())


def pct(v, _=None):
    return f"{100 * v:g}%"


def dollars(v, _=None):
    return "$" + np.format_float_positional(v, trim="-")


def envelope_line(ax, env, x_max, label, color, rows, panel=None, lw=2.2, z=3, x_scale=1.0):
    env = np.asarray(env, float)
    xs, ys = np.r_[env[:, 0] / x_scale, x_max], np.r_[env[:, 1], env[-1, 1]]
    ax.plot(xs, ys, color=color, lw=lw, label=label, zorder=z)
    rows.extend({"panel": panel, "series": label, "x": c / x_scale, "quality": q} for c, q in env)


def fig1():
    r = results.read("frontier_routerbench")
    cur, ref = r["primary_curves"], r["reference_model"]
    single, x_max, rows = cur["single_models"], 6e-3, []
    c_ref = single[ref]["cost"]
    fig, ax = S.figure()
    envelope_line(ax, cur["single_mix_envelope"], x_max, "Best mix of single models", S.INK_2, rows, lw=1.6, z=2)
    envelope_line(ax, cur["task-mean"]["envelope"], x_max, "Task-type router", COLOR["task-mean"], rows)
    envelope_line(ax, cur["ridge text+task"]["envelope"], x_max, "Ridge text router", COLOR["ridge text+task"], rows)
    envelope_line(ax, cur["oracle"]["envelope"], x_max, "Oracle (knows the true quality)", COLOR["oracle"], rows)
    S.dot(ax, [v["cost"] for v in single.values()], [v["quality"] for v in single.values()], S.CONTEXT, size=42,
          zorder=5, label="Single models")
    env = np.asarray(cur["single_mix_envelope"])
    for name, v in single.items():
        rows.append({"panel": None, "series": f"single model: {name}", "x": v["cost"], "quality": v["quality"]})
        on_env = np.any(np.isclose(env[:, 0], v["cost"]) & np.isclose(env[:, 1], v["quality"]))
        if name == "Yi-34B-Chat":
            S.note(ax, v["cost"], v["quality"], SHORT[name], xytext=(75, -6), textcoords="offset points",
                   arrowprops={"arrowstyle": "-", "color": S.INK_2, "lw": 0.7, "shrinkB": 4})
        elif on_env or name == ref:
            S.note(ax, v["cost"], v["quality"], SHORT[name], xytext=(7, -11), textcoords="offset points")
    ax.axvline(0.25 * c_ref, color=S.AXIS, lw=0.9, zorder=1)
    S.note(ax, 0.25 * c_ref, 0.948, "25% of GPT-4's cost", xytext=(5, 0), textcoords="offset points")
    ax.set_xscale("log")
    ax.set_xlim(3.5e-5, x_max)
    ax.set_ylim(0.15, 0.97)
    ticks(ax, [5e-5, 1e-4, 2e-4, 5e-4, 1e-3, 2e-3, 5e-3], dollars)
    S.percent_axis(ax)
    ax.set_xlabel("Mean cost per query, log scale")
    ax.set_ylabel("Mean quality on held-out queries")
    n_test = results.read("predictors")["seeds"][str(r["primary_seed"])]["test"]
    ax.set_title(f"RouterBench: quality against cost ({n_test:,} held-out queries, split seed {r['primary_seed']})")
    ax.legend(loc="lower right")
    return S.save(fig, "fig1_routerbench_frontier", pd.DataFrame(rows).rename(columns={"x": "cost_dollars"}))


def fig2():
    b = results.read("bank")
    grid, cur, cs, ref = (np.asarray(b["curve_grid_fraction_of_reference"]), b["curves_60_splits"],
                          b["cold_start"], b["reference_model"])
    n_splits, fit = len(b["splits"]), b["fit_fraction"]
    mmlu = cs["family_router_at_price_0"]["by_family"]["mmlu_pro"]["calibration_tasks"]
    fig, (a1, a2) = S.figure(2, size=S.PAIR, sharey=True)
    rows, x_max = [], 3.0
    series = (("single_mix", "Best mix of single models", S.INK_2, 1.6),
              ("family", "Family router", COLOR["family"], 2.2),
              ("category", "Category router", COLOR["category"], 2.2), ("oracle", "Oracle", COLOR["oracle"], 2.2))
    for key, label, color, lw in series:
        m = np.asarray(cur[key]["mean"], float)
        a1.plot(grid, m, color=color, lw=lw, label=label)
        rows += [{"panel": f"{n_splits} splits", "series": label, "cost_fraction_of_reference": g, "quality": v,
                  "quality_p5": lo, "quality_p95": hi}
                 for g, v, lo, hi in zip(grid, m, cur[key]["p5"], cur[key]["p95"], strict=True)]
    a1.fill_between(grid, np.asarray(cur["family"]["p5"], float), np.asarray(cur["family"]["p95"], float),
                    color=COLOR["family"], alpha=0.12, lw=0, zorder=1)
    S.note(a1, 0.17, 0.795, f"Shaded: family router, 5th to 95th\npercentile over {n_splits} splits", va="top")
    c_ref = cs["single_models"][ref]["cost"]
    for key, label, color, lw in series:
        env = cs["single_mix_envelope"] if key == "single_mix" else cs[key]["envelope"]
        envelope_line(a2, env, x_max, label, color, rows, panel="cold start", lw=lw, x_scale=c_ref)
    for ax, pts, panel in ((a1, {k: (v["cost_fraction_of_reference"], v["quality"])
                                 for k, v in cur["single_models_mean"].items()}, f"{n_splits} splits"),
                           (a2, {k: (v["cost"] / c_ref, v["quality"]) for k, v in cs["single_models"].items()},
                            "cold start")):
        S.dot(ax, [p[0] for p in pts.values()], [p[1] for p in pts.values()], S.CONTEXT, size=42, zorder=5,
              label="Single models")
        for name, (x, y) in pts.items():
            rows.append({"panel": panel, "series": f"single model: {name}", "cost_fraction_of_reference": x,
                         "quality": y})
    for name, offset, ha in (("glm-5-3-flash", (7, -11), "left"), ("deepseek-v4-pro", (0, 11), "center")):
        x, y = cs["single_models"][name]["cost"] / c_ref, cs["single_models"][name]["quality"]
        S.note(a2, x, y, SHORT[name], xytext=offset, textcoords="offset points", ha=ha)
    fam = cs["family"]["max_quality"]
    S.note(a2, 0.13, fam, f"Family router stops at {100 * fam:.1f}%: a tie on {mmlu}\ncalibration tasks sends MMLU-Pro "
           "to GLM 5.3 Flash", xytext=(0, -24), textcoords="offset points", va="top")
    for ax, title in ((a1, f"{n_splits} splits: fit on {fit:.0%}, score the other {1 - fit:.0%}"),
                      (a2, f"Cold start: fit on {b['calibration_tasks']} calibration tasks")):
        ax.set_xscale("log")
        ax.set_xlim(0.12, x_max)
        ticks(ax, [0.15, 0.25, 0.5, 1.0, 2.0], pct)
        ax.set_xlabel("Mean cost as a share of DeepSeek V4 Pro's, log scale")
        ax.set_title(title)
    a1.set_ylim(0.76, 0.96)
    ticks(a1, np.arange(0.76, 0.961, 0.02), lambda v, _: f"{100 * v:.0f}%", axis="y")
    a1.set_ylabel("Mean quality on scored tasks")
    a1.legend(loc="lower right", fontsize=10)
    fig.suptitle("Response bank: quality against cost", x=0.01, ha="left", fontweight="bold", fontsize=14)
    for rw in rows:
        if "x" in rw:
            rw["cost_fraction_of_reference"] = rw.pop("x")
    return S.save(fig, "fig2_bank_frontier", pd.DataFrame(rows))


def fig3():
    d = results.read("duality")
    picks = (("task-mean", 0.05, "Task-type predictions"), ("oracle", 0.05, "True quality (oracle)"))
    fig, axes = S.figure(2, size=S.PAIR)
    rows = []
    for ax, (kind, f, label) in zip(axes, picks, strict=True):
        c = next(c for c in d["curves"] if c["kind"] == kind and abs(c["budget_fraction"] - f) < 1e-12)
        lam, phi = np.asarray(c["price"]), np.asarray(c["phi"])
        ax.plot(lam, phi, color=S.SERIES[0], label="Dual function φ(λ)")
        ax.axhline(c["f_star"], color=S.INK_2, lw=1.0, zorder=1, label="Best plan's quality f*")
        S.dot(ax, [c["price_star"]], [c["f_star"]], S.SERIES[1], size=80, zorder=6, label="Optimal price λ*")
        top = phi.max()
        tx, ty = ((c["price_star"] + 0.15 * lam[-1], c["f_star"] + 0.25 * (top - c["f_star"])) if kind == "task-mean"
                  else (0.32 * lam[-1], c["f_star"] + 0.6 * (top - c["f_star"])))
        S.note(ax, c["price_star"], c["f_star"], f"λ* = {c['price_star']:.2f}\nφ(λ*) = f* = {100 * c['f_star']:.1f}%",
               xytext=(tx, ty), textcoords="data",
               arrowprops={"arrowstyle": "-", "color": S.INK_2, "lw": 0.7, "shrinkB": 5})
        ax.set_title(f"{label}, budget {f:.0%} of GPT-4's cost")
        ax.set_xlabel("Price λ (quality per unit of GPT-4's mean cost)")
        ax.set_xlim(0, lam[-1])
        if phi.max() - phi.min() > 0.03:
            S.percent_axis(ax)
        else:
            ticks(ax, np.arange(np.ceil(phi.min() * 1000) / 1000, phi.max() + 1e-9, 0.001),
                  lambda v, _: f"{100 * v:.1f}%", axis="y")
        rows += [{"predictions": kind, "budget_fraction": f, "price": x, "phi": y, "f_star": c["f_star"],
                  "price_star": c["price_star"], "unit_dollars": c["unit_dollars"]}
                 for x, y in zip(lam, phi, strict=True)]
    axes[0].set_ylabel("φ(λ), an upper bound on quality")
    axes[0].legend(loc="upper right")
    fig.suptitle(f"The dual function is convex and touches the optimum at λ* ({d['n']:,} queries)", x=0.01,
                 ha="left", fontweight="bold", fontsize=14)
    return S.save(fig, "fig3_dual_function", pd.DataFrame(rows))


def fig4():
    n = results.read("numerics")
    H = [h for h in n["histories"] if abs(h["budget_fraction"] - 0.05) < 1e-12]

    def get(units, step):
        h = next(h for h in H if h["units"] == units and h["step"] == step)
        gap = np.asarray(h["best_gap"], float)
        return np.asarray(h["iteration"]), np.where(gap > 0, gap, np.nan), gap

    fig, (a1, a2) = S.figure(2, size=S.PAIR, sharey=True)
    rows = []
    panels = ((a1, (("normalized", "diminishing a=R/G", "Diminishing step a/√k, a = R/G"),
                    ("normalized", "polyak", "Polyak step (uses the optimum)"))),
              (a2, (("normalized", "diminishing a=1", "Costs divided by GPT-4's mean cost"),
                    ("raw", "diminishing a=1", "Costs in dollars"))))
    for p, (ax, lines) in enumerate(panels):
        for i, (units, step, label) in enumerate(lines):
            it, gap, raw = get(units, step)
            k = 2 * p + i
            ax.plot(it, gap, color=S.SERIES[k], label=label, marker=S.MARKERS[k], markevery=12, markersize=5)
            rows += [{"panel": "step rules" if ax is a1 else "units", "units": units, "step": step, "iteration": k,
                      "best_gap": g} for k, g in zip(it, raw, strict=True)]
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Iteration, log scale")
        ax.legend(loc="upper right" if ax is a1 else "lower left", fontsize=10.5)
    a1.set_title("Two step rules (normalized costs)")
    a2.set_title("Same step a/√k with a = 1, two cost units")
    a1.set_ylabel("Best dual value minus optimum, log scale")
    a1.set_ylim(1e-12, 2)
    fig.suptitle("Projected subgradient on the dual (task-type predictions, budget 5% of GPT-4's cost)",
                 x=0.01, ha="left", fontweight="bold", fontsize=14)
    return S.save(fig, "fig4_subgradient", pd.DataFrame(rows))


def fig5():
    s = results.read("sensitivity")
    d = results.read("duality")
    fig, (a1, a2) = S.figure(2, size=S.PAIR, sharex=True)
    rows = []
    labels = {"oracle": "True quality (oracle)", "task-mean": "Task-type predictions"}
    for c in s["curves"]:
        color = COLOR[c["kind"]]
        P = pd.DataFrame(c["points"]).sort_values("budget_fraction")
        a1.plot(P.budget_fraction, P.f_star, color=color, label=labels[c["kind"]])
        price = P.price.where(P.price > 0)
        a2.plot(P.budget_fraction, price, color=color, label=labels[c["kind"]], drawstyle="steps-mid")
        rows += [{"predictions": c["kind"], **rec, "unit_dollars": c["unit_dollars"]} for rec in c["points"]]
        if c["kind"] == "task-mean":
            for b0 in (0.02, 0.10):
                row = results.resolve(d, f"rows[kind=task-mean,budget_fraction={b0}]")
                x0, f0, lam0 = b0, row["f_star"], row["price_highs"]
                dx = min(0.025, 0.06 / lam0)
                xs = np.array([x0 - dx, x0 + dx])
                a1.plot(xs, f0 + lam0 * (xs - x0), color=S.INK, lw=1.1, zorder=5)
                S.dot(a1, [x0], [f0], color, size=46, zorder=6)
                S.note(a1, x0, f0, f"slope = λ* = {lam0:.2f}", xytext=(10, -16), textcoords="offset points")
                S.dot(a2, [x0], [lam0], color, size=46, zorder=6)
    a1.set_title("Best quality f*(B) against the budget")
    a2.set_title("Shadow price λ*(B) = slope of f*(B)")
    for ax in (a1, a2):
        ax.set_xlim(0, 0.30)
        ticks(ax, [0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30], pct)
        ax.set_xlabel("Budget B, share of GPT-4's mean cost")
    S.percent_axis(a1)
    a1.set_ylabel("Best mean quality")
    a2.set_yscale("log")
    a2.set_ylabel("λ* (quality per unit of GPT-4's cost), log scale")
    free = results.resolve(s, "curves[kind=oracle]/budget_fraction_where_price_reaches_0")
    S.note(a2, 0.08, 0.06, f"Oracle: the price drops to 0 at {free:.1%},\nwhere the budget stops binding",
           va="center")
    a2.set_ylim(0.025, None)
    a1.legend(loc="lower right")
    return S.save(fig, "fig5_shadow_price", pd.DataFrame(rows))


def fig6():
    sc = results.read("scaling")
    rows_in = [r for r in sc["rows"] if abs(r["budget_fraction"] - 0.05) < 1e-12]
    methods = (("highs", "LP solver (HiGHS)"), ("clarabel", "LP, interior point (Clarabel)"),
               ("dual_exact", "Dual: price search, closed-form rule, tie fill"))
    fig, ax = S.figure()
    rows = []
    for i, (m, label) in enumerate(methods):
        n = np.array([r["n"] for r in rows_in])
        t = np.array([r[m]["median_seconds"] for r in rows_in])
        ax.plot(n, t, color=S.SERIES[i], marker=S.MARKERS[i], label=label)
        exp = sc["summary"]["growth_exponent"][f"{m}_0.05"]
        S.note(ax, n[-1], t[-1], f"slope {exp:.1f}", xytext=(8, 0), textcoords="offset points")
        rows += [{"method": m, "n_queries": a, "median_seconds": b, "growth_exponent": exp}
                 for a, b in zip(n, t, strict=True)]
    ax.set_xscale("log")
    ax.set_yscale("log")
    ratio = max(r["dual_exact"]["median_seconds"] / r["dual_rule"]["median_seconds"] for r in rows_in)
    rows += [{"method": "dual_rule", "n_queries": r["n"], "median_seconds": r["dual_rule"]["median_seconds"],
              "growth_exponent": sc["summary"]["growth_exponent"]["dual_rule_0.05"]} for r in rows_in]
    S.note(ax, 500, 1.5e-2, f"The dual rule alone (no tie fill) takes the same time\nwithin a factor of {ratio:.2f}, "
           "so it is not drawn", va="center")
    ticks(ax, [500, 1000, 2000, 4000, 10950], lambda v, _: f"{v:,.0f}")
    ax.set_xlim(420, 16000)
    ax.set_xlabel(f"Queries, log scale (11 models, budget 5%, median of {sc['repeats']} runs)")
    ax.set_ylabel("Seconds, log scale")
    hi, du = sc["summary"]["highs_seconds_at_largest"]["0.05"], sc["summary"]["dual_exact_seconds_at_largest"]["0.05"]
    ax.set_title(f"Solve time: at {sc['summary']['largest_n']:,} queries the LP takes {hi:.1f} s, "
                 f"the dual {1000 * du:.0f} ms")
    ax.legend(loc="upper left", fontsize=10.5)
    return S.save(fig, "fig6_scaling", pd.DataFrame(rows))


def fig7():
    cu = results.read("optimizers_curse")
    summ, bank = cu["summary"], cu["bank"]
    fixes = (("base", "No fix"), ("lcb", "Lower confidence bound"), ("shrink", "Shrink toward the global mean"))
    preds = (("task-mean", "Task mean"), ("ridge text+task", "Ridge,\ntext + task"),
             ("ridge text", "Ridge,\ntext only"))
    fig, axes = S.figure(3, size=S.TRIPLE)
    rows = []
    for ax, f in zip(axes[:2], ("0.05", "0.25"), strict=True):
        for pi, (pk, _) in enumerate(preds):
            for fi, (fk, flabel) in enumerate(fixes):
                rec = summ[pk][f][fk]
                pos, planned, delivered = pi * 4 + fi, rec["planned"]["mean"], rec["delivered"]["mean"]
                ax.plot([pos, pos], [planned, delivered], color=S.AXIS, lw=1.4, zorder=2)
                S.dot(ax, [pos], [planned], S.SERIES[fi], marker=S.MARKERS[fi], filled=False, size=58)
                S.dot(ax, [pos], [delivered], S.SERIES[fi], marker=S.MARKERS[fi], size=58)
                rows.append({"panel": f"RouterBench, budget {float(f):.0%}", "predictor": pk, "fix": flabel,
                             "planned_mean": planned, "delivered_mean": delivered,
                             "gap_mean": rec["gap"]["mean"], "gap_std": rec["gap"]["std"],
                             "delivered_change_vs_no_fix": rec.get("delivered_change", {}).get("mean")})
        ax.set_xticks([1, 5, 9], [p[1] for p in preds])
        ax.set_xlim(-0.8, 10.8)
        ax.set_title(f"RouterBench, budget {float(f):.0%} of GPT-4's cost")
        ax.grid(axis="x", visible=False)
        S.percent_axis(ax)
    n = bank["splits"]
    cats = (("family", "sixty_splits", f"Family,\n{n} splits"), ("category", "sixty_splits", f"Category,\n{n} splits"),
            ("family", "cold_start", "Family,\ncold start"), ("category", "cold_start", "Category,\ncold start"))
    ax = axes[2]
    for pos, (lab, proto, _) in enumerate(cats):
        rec = bank[proto][lab]["0.5"]
        planned = rec["planned"]["mean"] if proto == "sixty_splits" else rec["planned"]
        delivered = rec["delivered"]["mean"] if proto == "sixty_splits" else rec["delivered"]
        ax.plot([pos, pos], [planned, delivered], color=S.AXIS, lw=1.4, zorder=2)
        S.dot(ax, [pos], [planned], S.SERIES[0], filled=False, size=58)
        S.dot(ax, [pos], [delivered], S.SERIES[0], size=58)
        rows.append({"panel": "Response bank, budget 50%", "predictor": f"{lab} ({proto})", "fix": "No fix",
                     "planned_mean": planned, "delivered_mean": delivered, "gap_mean": planned - delivered})
    ax.set_xticks(range(4), [c[2] for c in cats])
    ax.set_xlim(-0.6, 3.6)
    ax.grid(axis="x", visible=False)
    ax.set_title("Response bank, 50% of DeepSeek V4 Pro's cost")
    S.percent_axis(ax)
    axes[0].set_ylabel("Mean quality")
    handles = [Line2D([], [], color=S.SERIES[i], marker=S.MARKERS[i], lw=0, markersize=8, label=lab)
               for i, (_, lab) in enumerate(fixes)]
    handles += [Line2D([], [], color=S.INK_2, marker="o", lw=0, markersize=8, markerfacecolor="white",
                       label="Planned (what the LP expects)"),
                Line2D([], [], color=S.INK_2, marker="o", lw=0, markersize=8, label="Delivered (true quality)")]
    fig.legend(handles=handles, loc="outside lower center", ncols=5, fontsize=10.5)
    fig.suptitle("Optimizer's curse: planned against delivered quality on held-out data (RouterBench: mean of "
                 f"{len(cu['seeds'])} splits)", x=0.01, ha="left", fontweight="bold", fontsize=14)
    return S.save(fig, "fig7_optimizers_curse", pd.DataFrame(rows))


def fig8():
    c = results.read("caps")
    rows_in = [r for r in c["rows"] if r["predictor"] == "task-mean"]
    fig, (a1, a2) = S.figure(2, size=S.PAIR)
    rows = []
    fr = [r["budget_fraction"] for r in rows_in]
    series = (("lp_q_rounded", "LP with caps, rounded", S.SERIES[0], "o"),
              ("greedy_q", "Tuned greedy with caps", S.SERIES[1], "s"),
              ("uncapped_lp_q", "LP without caps", S.CONTEXT, "^"))
    for key, label, color, marker in series:
        y = [r[key] for r in rows_in]
        a1.plot(range(len(fr)), y, color=color, marker=marker, label=label, lw=1.6 if color == S.CONTEXT else 2.2)
        rows += [{"panel": "quality", "series": label, "budget_fraction": f, "value": v}
                 for f, v in zip(fr, y, strict=True)]
    gain = [r["lp_rounded_minus_greedy_q"] for r in rows_in]
    lines = "\n".join(f"+{100 * g:.1f} points at {f:.0%}" for g, f in zip(gain, fr, strict=True))
    S.note(a1, 0.03, 0.97, "LP over tuned greedy:\n" + lines, xycoords="axes fraction", va="top")
    rows += [{"panel": "gain", "series": "LP rounded minus greedy", "budget_fraction": f, "value": g}
             for f, g in zip(fr, gain, strict=True)]
    a1.set_xlim(-0.25, 2.25)
    a1.set_xticks(range(len(fr)), [f"{f:.0%}" for f in fr])
    a1.set_xlabel("Budget, share of GPT-4's mean cost")
    a1.set_ylabel("True mean quality")
    a1.set_title("Caps on traffic share: LP against tuned greedy")
    S.percent_axis(a1)
    a1.legend(loc="lower right")
    models = sorted({m for r in rows_in for m, p in r["cap_prices"].items() if p > 1e-9},
                    key=lambda m: -max(r["cap_prices"][m] for r in rows_in))
    for i, r in enumerate(rows_in):
        ys = np.arange(len(models)) + (i - 1) * 0.22
        xs = [r["cap_prices"][m] for m in models]
        a2.hlines(ys, 0, xs, color=BUDGET_RAMP[i], lw=2.4, label=f"Budget {r['budget_fraction']:.0%}")
        S.dot(a2, xs, ys, BUDGET_RAMP[i], size=36)
        rows += [{"panel": "cap prices", "series": m, "budget_fraction": r["budget_fraction"],
                  "value": r["cap_prices"][m], "cap": c["caps"][m]} for m in models]
    a2.set_yticks(range(len(models)), [f"{SHORT[m]} (cap {c['caps'][m]:.0%})" for m in models])
    a2.invert_yaxis()
    a2.grid(axis="y", visible=False)
    a2.set_xlabel("Cap price μ (quality gained per unit of extra traffic share)")
    a2.set_title("Prices of the binding caps")
    a2.legend(loc="lower right")
    fig.suptitle(f"Traffic caps, task-type predictions, {c['n']:,} queries", x=0.01, ha="left", fontweight="bold",
                 fontsize=14)
    return S.save(fig, "fig8_caps", pd.DataFrame(rows))


def fig9():
    t = results.read("toy")
    fig, ax = S.figure(size=(7.2, 4.6))
    F = pd.DataFrame(t["frontier"])
    ax.plot(F.total_budget, F.total_quality_lp, color=S.SERIES[0], label="LP optimum for each budget")
    names = {("cheap", "cheap"): "both on cheap", ("cheap", "strong"): "hard query on strong",
             ("strong", "cheap"): "easy query on strong", ("strong", "strong"): "both on strong"}
    rows = [{"series": "LP frontier", "total_cost": a, "total_quality": b}
            for a, b in zip(F.total_budget, F.total_quality_lp, strict=True)]
    offsets = {"both on cheap": (10, -4), "hard query on strong": (10, -14), "easy query on strong": (10, 0),
               "both on strong": (-10, 12)}
    for p in t["plans"]:
        S.dot(ax, [p["total_cost"]], [p["total_quality"]], S.CONTEXT, size=60, zorder=5)
        label = names[(p["easy"], p["hard"])]
        S.note(ax, p["total_cost"], p["total_quality"], label, xytext=offsets[label], textcoords="offset points",
               ha="right" if label == "both on strong" else "left")
        rows.append({"series": f"plan: {label}", "total_cost": p["total_cost"], "total_quality": p["total_quality"]})
    for key, text in (("11.0", None), ("15.5", "easy query split 50/50")):
        B = float(key)
        q = t["budgets"][key]["solvers"]["highs"]["total_quality"]
        ax.axvline(B, color=S.AXIS, lw=0.9, zorder=1)
        S.dot(ax, [B], [q], S.SERIES[1], size=80, zorder=6)
        S.note(ax, B, 1.145, f"B = {B:g}", xytext=(5, 0), textcoords="offset points")
        if text:
            S.note(ax, B, q, text, xytext=(10, -16), textcoords="offset points")
        rows.append({"series": f"budget {key}", "total_cost": B, "total_quality": q})
    ax.scatter([], [], s=60, color=S.CONTEXT, label="The four possible whole plans")
    ax.scatter([], [], s=80, color=S.SERIES[1], label="LP optimum at the two budgets")
    ax.set_xlim(0, 22)
    ax.set_ylim(1.12, 1.99)
    ax.set_xlabel("Total cost B")
    ax.set_ylabel("Total quality")
    ax.set_title("Toy instance: two queries, two models")
    ax.legend(loc="upper left")
    return S.save(fig, "fig9_toy", pd.DataFrame(rows))


def fig10():
    ip = results.read("interior_point")
    sm, P = ip["summary"], pd.DataFrame(ip["path"])
    fig, (a1, a2) = S.figure(2, size=S.PAIR, sharex=True)
    a1.plot(P.t, P.gap_bound, color=S.CONTEXT, ls="--", lw=1.6, label="Bound m/t")
    a1.plot(P.t, P.gap, color=S.SERIES[0], marker=S.MARKERS[0], markersize=6, label="Primal gap f* − f(x(t))")
    dual_gap = P.phi_minus_f_star.where(P.phi_minus_f_star > 0)
    a1.plot(P.t, dual_gap, color=S.SERIES[1], marker=S.MARKERS[1], markersize=6, label="Dual gap φ(λ(t)) − f*")
    a1.set_xscale("log")
    a1.set_yscale("log")
    a1.set_ylabel("Gap in mean quality, log scale")
    a1.set_title("At every centre, primal gap + dual gap ≤ m/t")
    k, m, share = sm["vanishing"]["count"], ip["m_inequalities"], sm["predicted_gap_over_bound"]
    S.note(a1, 0.03, 0.04, f"For large t the primal gap is {share:.3f} × m/t:\n{k} of the {m} inequalities "
           f"are tight\nat the limit, and {k}/{m} = {share:.3f}", xycoords="axes fraction", va="bottom")
    a1.legend(loc="upper right", fontsize=10.5)
    star, last = sm["price_star"], P.price.iloc[-1]
    a2.axhline(star, color=S.INK, lw=1.1, zorder=2)
    a2.plot(P.t, P.price, color=S.SERIES[1], marker=S.MARKERS[1], markersize=6, zorder=4)
    S.note(a2, P.t.iloc[-1], star, f"λ* = {star:.4f}\n(HiGHS, Clarabel, bisection)", xytext=(-6, 28),
           textcoords="offset points", ha="right", va="bottom")
    S.note(a2, 0.97, 0.95, f"Last centre: {last:.6f},\nrelative difference {sm['barrier_price_rel_diff']:.1e}",
           xycoords="axes fraction", ha="right", va="top")
    a2.set_ylabel("λ (quality per unit of GPT-4's cost)")
    a2.set_title("Price estimate λ(t) = 1/(t·s) settles on λ*")
    for ax in (a1, a2):
        ax.set_xlabel("Barrier weight t, log scale")
    fig.suptitle(f"Log-barrier method by hand: {ip['n_queries']} queries × {len(ip['models'])} models, budget "
                 f"{ip['budget_fraction']:.0%} of GPT-4's cost, task-type predictions",
                 x=0.01, ha="left", fontweight="bold", fontsize=14)
    rows = P[["t", "gap_bound", "gap", "phi_minus_f_star", "price"]].assign(price_star=star)
    return S.save(fig, "fig10_central_path", rows)


if __name__ == "__main__":
    for make in (fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9, fig10):
        print("wrote", make().name)
