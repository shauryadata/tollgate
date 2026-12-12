"""Step 4.7. Numerical behavior, for the difficulties slide.

1. Subgradient method in raw dollars against normalized units: iterations to reach 1e-6 for several
   step choices. The diminishing step a / sqrt(k) has units, so the same number a is a different step
   in each unit system. The Polyak step and a = R / G are scale-free.
2. Bisection on the same instances, as best dual value per rule evaluation, for comparison.
3. The tie epsilon of the feasibility code, argmax(q - lam c - 1e-12 c) in raw dollars. At lam = 0 the
   epsilon is about 1e-17 for cheap models, below the spacing of floating-point numbers near 1, so ties
   at quality 1 are not always broken toward the cheaper model.
4. Interior point: how the rows are scaled changes Clarabel's accuracy (mean form against total form).
Writes results/numerics.json.
"""

import numpy as np

from tollgate import legacy
from tollgate.evaluate import instances
from tollgate.optim import dual, kkt, lp
from tollgate.optim.subgradient import projected_subgradient, step_scale
from tollgate.results import Run

N, ITERS, POLYAK_ITERS = 3000, 5000, 400
FEAS_A_RAW = 2e7  # the feasibility run's diminishing step, raw dollars
SAMPLE = np.unique(np.geomspace(1, ITERS, 160).astype(int)) - 1

run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})

# ---------- 1 and 2: subgradient in two unit systems, and bisection ----------
sub_rows, histories = [], []
for kind, frac in (("oracle", 0.02), ("oracle", 0.05), ("task-mean", 0.02), ("task-mean", 0.05)):
    p = instances.problem(N, frac, kind)
    f = lp.solve_highs(p).objective
    # A raw price is quality per dollar and normalized costs are dollars / unit, so the normalized price is
    # the raw price times unit.
    systems = {"raw": (p.C, p.budget, p.unit), "normalized": (p.Cn, p.b, 1.0)}
    for units, (C, b, to_norm) in systems.items():
        steps = {"diminishing a=1": 1.0,
                 "diminishing a=feasibility": FEAS_A_RAW * (1.0 if units == "raw" else p.unit**2),
                 "diminishing a=R/G": step_scale(p.Q, C, b)["a"], "polyak": None}
        for label, a in steps.items():
            rule = "polyak" if a is None else "diminishing"
            h = projected_subgradient(p.Q, C, b, POLYAK_ITERS if a is None else ITERS, rule, a=a or 1.0, phi_star=f)
            gap = h.best - f
            k = int(np.argmin(h.phi))
            sub_rows.append({
                "kind": kind, "budget_fraction": frac, "units": units, "step": label, "a": a,
                "iterations": len(gap), "iterations_to_1e-6": h.iterations_to(f, 1e-6),
                "gap_at_100": float(gap[min(99, len(gap) - 1)]), "gap_at_400": float(gap[min(399, len(gap) - 1)]),
                "gap_final": float(gap[-1]), "price_at_best_normalized": float(h.lam[k] * to_norm),
                "max_price_normalized": float(h.lam.max() * to_norm),
            })
            idx = SAMPLE[SAMPLE < len(gap)]
            histories.append({"kind": kind, "budget_fraction": frac, "units": units, "step": label,
                              "iteration": idx + 1, "best_gap": gap[idx]})
    trace = []
    dual.bisect_price(p.Q, p.Cn, p.b, trace=trace)
    best = np.minimum.accumulate([dual.phi(p.Q, p.Cn, p.b, lam) for lam, _ in trace]) - f
    hit = np.where(best <= 1e-6)[0]
    sub_rows.append({"kind": kind, "budget_fraction": frac, "units": "normalized", "step": "bisection", "a": None,
                     "iterations": len(trace), "iterations_to_1e-6": int(hit[0]) + 1 if len(hit) else None,
                     "gap_final": float(best[-1])})
    histories.append({"kind": kind, "budget_fraction": frac, "units": "normalized", "step": "bisection",
                      "iteration": np.arange(1, len(best) + 1), "best_gap": best})
    print(kind, frac, "done")

for r in sub_rows:
    print(f"{r['kind']:9s} {r['budget_fraction']:.2f} {r['units']:10s} {r['step']:26s} it1e-6={r['iterations_to_1e-6']}"
          f" final={r['gap_final']:.1e}")


def same_iterates(step: str) -> float:
    """Largest gap between the raw and normalized runs of one step rule, over all instances."""
    out = 0.0
    for kind, frac in {(r["kind"], r["budget_fraction"]) for r in sub_rows}:
        g = {r["units"]: r["gap_final"] for r in sub_rows
             if r["kind"] == kind and r["budget_fraction"] == frac and r["step"] == step}
        out = max(out, abs(g["raw"] - g["normalized"]))
    return out


# ---------- 3: the feasibility tie epsilon ----------
t = instances.routerbench_test()
Q, C = t["Q"], t["C"]
unit = C[:, instances.REFERENCE].mean()
rows_all = np.arange(len(Q))
legacy_a, exact_a = legacy.dual_assign(Q, C, 0.0), dual.assign(Q, C / unit, 0.0)
tied = (Q == Q.max(1, keepdims=True)).sum(1) >= 2
differ = legacy_a != exact_a
eps = 1e-12 * C
lost = (Q - eps == Q) & (Q == 1.0)
lams_raw = np.concatenate([[0.0], np.logspace(-1, 7, 240)])
hull_legacy = legacy.upper_envelope(legacy.sweep(Q, C, Q, C, lams_raw))
exact_plans = (dual.assign(Q, C / unit, lam * unit) for lam in lams_raw)
hull_exact = legacy.upper_envelope(np.array([(C[rows_all, a].mean(), Q[rows_all, a].mean()) for a in exact_plans]))
ties = {
    "queries": len(Q), "queries_tied_at_max_quality": int(tied.sum()),
    "queries_assigned_differently_at_price_0": int(differ.sum()),
    "mean_cost_at_price_0_legacy": float(C[rows_all, legacy_a].mean()),
    "mean_cost_at_price_0_exact": float(C[rows_all, exact_a].mean()),
    "mean_quality_at_price_0_legacy": float(Q[rows_all, legacy_a].mean()),
    "mean_quality_at_price_0_exact": float(Q[rows_all, exact_a].mean()),
    "cells_at_quality_1_where_epsilon_is_lost": int(lost.sum()), "cells_at_quality_1": int((Q == 1.0).sum()),
    "largest_cost_where_epsilon_is_lost": float(C[lost].max()) if lost.any() else None,
    "float_spacing_at_1": float(np.spacing(1.0)),
    "envelope_max_quality_legacy": float(hull_legacy[-1, 1]), "envelope_max_quality_exact": float(hull_exact[-1, 1]),
    "envelope_cost_at_max_quality_legacy": float(hull_legacy[-1, 0]),
    "envelope_cost_at_max_quality_exact": float(hull_exact[-1, 0]),
}
print(ties)

# ---------- 4: Clarabel, mean form against total form ----------
forms = []
for kind in instances.KINDS:
    for n in (200, 1000, 3000):
        for frac in (0.02, 0.05, 0.10, 0.25):
            p = instances.problem(n, frac, kind)
            h = lp.solve_highs(p)
            for form in ("mean", "total"):
                s = lp.solve_cvxpy(p, form=form)
                rep = kkt.check(p, s, tol=1e-6)
                forms.append({"kind": kind, "n": n, "budget_fraction": frac, "form": form,
                              "objective_minus_highs": s.objective - h.objective,
                              "price_rel_diff": abs(s.lam - h.lam) / h.lam if h.lam > 1e-9 else None,
                              "kkt_worst": list(rep.worst()), "kkt_passed_1e-6": rep.passed,
                              "split_queries": len(s.split_queries(1e-6))})
form_summary = {}
for form in ("mean", "total"):
    sel = [r for r in forms if r["form"] == form]
    form_summary[form] = {
        "instances": len(sel), "kkt_passed_1e-6": sum(r["kkt_passed_1e-6"] for r in sel),
        "max_abs_objective_minus_highs": max(abs(r["objective_minus_highs"]) for r in sel),
        "max_price_rel_diff": max(r["price_rel_diff"] for r in sel if r["price_rel_diff"] is not None),
        "max_kkt_residual": max(r["kkt_worst"][1] for r in sel),
        "max_split_queries": max(r["split_queries"] for r in sel)}
print(form_summary)

summary = {
    "subgradient_raw_equals_normalized_max_gap_diff": {s: same_iterates(s) for s in
                                                        ("polyak", "diminishing a=R/G", "diminishing a=feasibility")},
    "tie_epsilon": {k: ties[k] for k in ("queries_tied_at_max_quality", "queries_assigned_differently_at_price_0",
                                         "mean_cost_at_price_0_legacy", "mean_cost_at_price_0_exact",
                                         "envelope_cost_at_max_quality_legacy", "envelope_cost_at_max_quality_exact")},
    "clarabel_forms": form_summary,
}
run.write("numerics", {
    "description": "Step 4.7: subgradient runs in raw dollars and normalized units (gaps are best dual value minus "
                   "f*), bisection's best dual value per rule evaluation, the feasibility tie epsilon on all "
                   "10,950 held-out queries, and Clarabel's accuracy with the rows divided by N (mean form) or "
                   "not (total form). See sensitivity.json for kink prices that depend on a one-ulp budget change.",
    "n": N, "summary": summary, "subgradient": sub_rows, "histories": histories, "tie_epsilon": ties,
    "clarabel_forms": forms,
})
