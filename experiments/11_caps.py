"""Caps variant on RouterBench: the LP with cap prices against tuned first-come-first-served greedy.

Ported from feas_rb_cap.py on the 3,000-query subsample (rng seed 608: the subsample is the first draw,
the arrival order the second). Caps: GPT-4 at most 10% of traffic, every other model at most 25%.
Plans are made on a predictor's quality and cost, then scored on true quality and cost.
The LP plan is turned into one model per query two ways: the feasibility way (largest share) and the
rounding of Step 3 (cheaper option), which cannot exceed the planned budget.

With task-mean predictions every query of a task type looks the same, so the LP has many optimal
plans. HiGHS picks a different one when costs are normalized than in raw dollars: the planned quality
and the number of queries of each type sent to each model agree, but which queries go where differs,
and that moves realized quality by up to about 0.002. Solved in raw dollars, the task-mean rows equal
the reproduced feasibility rows exactly, which is checked here.
Writes results/caps.json.
"""

import numpy as np

from tollgate import results
from tollgate.evaluate import instances
from tollgate.optim import caps as capsmod
from tollgate.optim import kkt, lp, rounding
from tollgate.optim.problem import RoutingProblem
from tollgate.results import Run

N, FRACTIONS = 3000, (0.05, 0.10, 0.25)
run = Run(__file__, seeds={"subsample_then_order": 608, "routerbench_split": 608})
t = instances.routerbench_test()
rng = np.random.default_rng(608)
sub = rng.choice(len(t["Q"]), size=N, replace=False)
order = rng.permutation(N)
names = t["names"]
gpt4 = instances.REFERENCE
Qs, Cs = t["Q"][sub], t["C"][sub]
unit = Cs[:, gpt4].mean()
caps = np.full(len(names), 0.25)
caps[gpt4] = 0.10
predictors = {"task-mean": (t["Qh"][sub], t["Ch"][sub]), "oracle": (Qs, Cs)}


def scored(a: np.ndarray) -> tuple[float, float]:
    """True mean quality and true mean cost (dollars) of a one-model-per-query plan."""
    return float(Qs[np.arange(N), a].mean()), float(Cs[np.arange(N), a].mean())


rows = []
for pname, (Qm, Cm) in predictors.items():
    for frac in FRACTIONS:
        B = frac * unit
        p = RoutingProblem(Qm, Cm, B, caps=caps, reference=gpt4, names=names, unit=unit)
        free = RoutingProblem(Qm, Cm, B, reference=gpt4, names=names, unit=unit)
        h, hf = lp.solve_highs(p), lp.solve_highs(free)
        h_raw = lp.solve_highs(RoutingProblem(Qm, Cm, B, caps=caps, reference=gpt4, unit=1.0))
        a_raw = h_raw.x.argmax(1)
        rep = kkt.check(p, h)
        q_lp_argmax, c_lp_argmax = scored(h.x.argmax(1))
        r = rounding.round_plan(p, h.x)
        q_lp_round, c_lp_round = scored(r["assignment"])
        a_g, lam_g = capsmod.greedy_tuned(Qm, p.Cn, p.b, caps, order)
        q_g, c_g = scored(a_g)
        q_free, c_free = scored(rounding.round_plan(free, hf.x)["assignment"])
        whole = np.where(h.x.max(1) > 1 - 1e-9)[0]
        rule = capsmod.priced_rule(Qm, p.Cn, h.lam, h.mu)
        rows.append({
            "predictor": pname, "budget_fraction": frac,
            "lp_planned_quality": h.objective, "lp_q_argmax": q_lp_argmax, "lp_cost_over_B_argmax": c_lp_argmax / B,
            "lp_planned_quality_raw_units": h_raw.objective, "lp_q_argmax_raw_units": scored(a_raw)[0],
            "queries_placed_differently_raw_vs_normalized": int((a_raw != h.x.argmax(1)).sum()),
            "lp_q_rounded": q_lp_round, "lp_cost_over_B_rounded": c_lp_round / B,
            "greedy_q": q_g, "greedy_cost_over_B": c_g / B, "greedy_price": lam_g,
            "lp_minus_greedy_q": q_lp_argmax - q_g, "lp_rounded_minus_greedy_q": q_lp_round - q_g,
            "uncapped_lp_q": q_free, "uncapped_cost_over_B": c_free / B,
            "quality_cost_of_caps": q_free - q_lp_round,
            "price": h.lam, "price_raw": h.lam_raw(p),
            "cap_prices": {names[j]: float(h.mu[j]) for j in range(len(names))},
            "binding": [names[j] for j in range(len(names)) if h.mu[j] > 1e-9],
            "shares": {names[j]: float(s) for j, s in enumerate(p.shares(h.x))},
            "split_queries": len(h.split_queries()), "kkt_passed": rep.passed,
            "priced_rule_agreement_on_whole_queries": float((rule[whole] == h.x[whole].argmax(1)).mean()),
        })
        x = rows[-1]
        print(f"{pname:9s} b={frac:.2f} LP {x['lp_q_argmax']:.5f} (rounded {x['lp_q_rounded']:.5f}) greedy "
              f"{x['greedy_q']:.5f} gain {x['lp_minus_greedy_q']:+.5f} binding {x['binding']} kkt {x['kkt_passed']}")

ref_rows = [r for r in results.read("reproduction")["caps_vs_greedy_3000"] if r["predictor"] == "task-mean"]
mine = [r for r in rows if r["predictor"] == "task-mean"]
pairs = list(zip(mine, ref_rows, strict=True))
match = {"max_abs_diff_lp_q_raw_units": max(abs(a["lp_q_argmax_raw_units"] - b["lp_q"]) for a, b in pairs),
         "max_abs_diff_lp_q_normalized": max(abs(a["lp_q_argmax"] - b["lp_q"]) for a, b in pairs),
         "max_abs_diff_planned_quality_raw_vs_normalized": max(
             abs(a["lp_planned_quality"] - a["lp_planned_quality_raw_units"]) for a in rows),
         "max_abs_diff_greedy_q": max(abs(a["greedy_q"] - b["greedy_q"]) for a, b in pairs),
         "binding_sets_equal": all(a["binding"] == b["binding"] for a, b in pairs)}
summary = {"matches_feasibility": match, "all_kkt_pass": all(r["kkt_passed"] for r in rows),
           "lp_beats_greedy_everywhere": all(r["lp_minus_greedy_q"] > 0 for r in rows),
           "lp_rounded_beats_greedy_everywhere": all(r["lp_rounded_minus_greedy_q"] > 0 for r in rows),
           "max_split_queries": max(r["split_queries"] for r in rows)}
print(summary)
run.write("caps", {
    "description": "Caps comparison (Step 3.7, ported from feas_rb_cap.py). Qualities and costs are true held-out "
                   "values of plans made on the predictor's numbers. cost_over_B is true mean cost over the "
                   "budget. Cap prices are quality per unit of traffic share, the same in any cost unit.",
    "n": N, "caps": {names[j]: float(caps[j]) for j in range(len(names))}, "unit_dollars": unit,
    "summary": summary, "rows": rows,
})
