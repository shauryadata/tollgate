"""Step 4.3. Brute force on tiny instances, and the pure dual rule's gap on RouterBench.

For instances with at most 8 queries and 3 models, enumerate every one-model-per-query plan.
Expected: LP optimum >= best plan within budget >= rounded LP plan >= LP optimum - 1/N.
Also measures how far the pure dual rule (one model per query, ties toward the cheaper model)
lands below the LP. Tied queries move together under the rule, so it can lose more than one query.
The grouped type repeats two rows, like the task-mean predictions, to produce such ties.
Writes results/brute_force.json.
"""

import itertools

import numpy as np

from tollgate.evaluate import instances
from tollgate.optim import dual, lp, rounding
from tollgate.optim.problem import RoutingProblem
from tollgate.results import Run

SEED, REPS = 608, 40
SIZES, MODELS, TYPES = range(3, 9), (2, 3), ("uniform", "binary", "routerbench", "grouped")
TOL = 1e-12

run = Run(__file__, seeds={"tiny_instances": SEED, "subsample": instances.SUBSAMPLE_SEED})
rng = np.random.default_rng(SEED)
rb = instances.routerbench_test()


def tiny(kind: str, n: int, m: int) -> tuple[np.ndarray, np.ndarray]:
    if kind == "routerbench":
        rows = rng.choice(len(rb["Q"]), n, replace=False)
        cols = np.sort(rng.choice(rb["Q"].shape[1], m, replace=False))
        return rb["Q"][np.ix_(rows, cols)], rb["C"][np.ix_(rows, cols)]
    tiers = np.geomspace(0.05, 1.0, m)
    if kind == "grouped":
        # Two task types with identical rows inside each, like the task-mean predictions.
        Qg, Cg = rng.uniform(0, 1, (2, m)), tiers * rng.uniform(0.5, 1.5, (2, m))
        g = np.arange(n) % 2
        return Qg[g], Cg[g]
    C = tiers * rng.uniform(0.5, 1.5, (n, m))
    Q = rng.integers(0, 2, (n, m)).astype(float) if kind == "binary" else rng.uniform(0, 1, (n, m))
    return Q, C


def all_plans(n: int, m: int) -> np.ndarray:
    return np.array(list(itertools.product(range(m), repeat=n)))


records, violations = [], []
for kind in TYPES:
    for n in SIZES:
        for m in MODELS:
            plans = all_plans(n, m)
            for _ in range(REPS):
                Q, C = tiny(kind, n, m)
                rows = np.arange(n)
                floor, top = C.min(1).mean(), C[rows, dual.assign(Q, C, 0.0)].mean()
                budget = floor + rng.uniform(0.05, 0.95) * (top - floor) if top > floor else floor * 1.5
                p = RoutingProblem(Q, C, budget, reference=0)
                plan_cost = C[rows, plans].mean(1)
                plan_q = Q[rows, plans].mean(1)
                ok = plan_cost <= budget * (1 + TOL)
                best_int = float(plan_q[ok].max())
                h = lp.solve_highs(p, method="highs-ds")
                r = rounding.round_plan(p, h.x)
                rule = dual.rule_plan(p)
                rule_q = float(Q[rows, rule].mean())
                rec = {"kind": kind, "n": n, "m": m, "lp": h.objective, "best_integral": best_int,
                       "rounded": r["quality_rounded"], "rule": rule_q, "split_queries": len(r["split_queries"]),
                       "rounded_budget_holds": r["budget_holds"],
                       "rule_budget_holds": bool(C[rows, rule].mean() <= budget * (1 + TOL)),
                       "integrality_gap_queries": (h.objective - best_int) * n,
                       "rounding_loss_queries": (h.objective - r["quality_rounded"]) * n,
                       "rule_gap_queries": (h.objective - rule_q) * n}
                checks = {"lp_ge_best_integral": h.objective >= best_int - TOL,
                          "best_integral_ge_rounded": best_int >= r["quality_rounded"] - TOL,
                          "rounded_within_one_query": rec["rounding_loss_queries"] <= 1 + 1e-9,
                          "rounded_feasible": r["budget_holds"], "rule_feasible": rec["rule_budget_holds"],
                          "rule_le_best_integral": rule_q <= best_int + TOL}
                rec.update(checks)
                records.append(rec)
                if not all(checks.values()):
                    violations.append(rec)


def describe(vals) -> dict:
    v = np.asarray(vals, float)
    return {"mean": float(v.mean()), "max": float(v.max()), "share_above_one_query": float((v > 1 + 1e-9).mean())}


by_type = {}
for kind in TYPES:
    sub = [r for r in records if r["kind"] == kind]
    by_type[kind] = {"instances": len(sub)} | {
        key: describe([r[key] for r in sub])
        for key in ("integrality_gap_queries", "rounding_loss_queries", "rule_gap_queries")}

# Pure dual rule on the 3,000-query RouterBench instances.
rb_rows = []
for kind in instances.KINDS:
    for frac in (0.02, 0.05, 0.10, 0.25):
        p = instances.problem(3000, frac, kind)
        h = lp.solve_highs(p)
        lo, hi = dual.bisect_price(p.Q, p.Cn, p.b)
        a_lo, a_hi = dual.assign(p.Q, p.Cn, lo), dual.assign(p.Q, p.Cn, hi)
        rule_q = float(p.Q[np.arange(p.N), a_hi].mean())
        rb_rows.append({"kind": kind, "budget_fraction": frac, "lp": h.objective, "rule": rule_q,
                        "rule_gap_queries": (h.objective - rule_q) * p.N,
                        "rule_unused_budget_share": 1 - dual.plan_cost(p.Cn, a_hi) / p.b,
                        "queries_tied_at_price": int((a_lo != a_hi).sum()) if hi > 0 else 0,
                        "price": h.lam})
        print(f"{kind:9s} b={frac:.2f} rule gap {rb_rows[-1]['rule_gap_queries']:.2f} queries, "
              f"{rb_rows[-1]['queries_tied_at_price']} tied at the price")

summary = {"tiny_instances": len(records), "violations": len(violations),
           "all_checks_pass": not violations, "by_type": by_type,
           "max_rounding_loss_queries": max(r["rounding_loss_queries"] for r in records),
           "max_rule_gap_queries": max(r["rule_gap_queries"] for r in records),
           "max_split_queries": max(r["split_queries"] for r in records)}
print({k: v for k, v in summary.items() if k != "by_type"})
for k, v in by_type.items():
    print(k, v)
run.write("brute_force", {
    "description": "Step 4.3: every one-model-per-query plan enumerated on tiny instances (3 to 8 queries, 2 or "
                   "3 models, budgets drawn between the cheapest plan and the best-quality plan; the grouped type "
                   "repeats two rows to create ties). Gaps are in "
                   "queries (mean quality difference times N). Then the pure dual rule against the LP on the "
                   "3,000-query RouterBench instances.",
    "sizes": list(SIZES), "models": MODELS, "types": TYPES, "reps_per_cell": REPS,
    "summary": summary, "violations": violations[:20], "routerbench_rule_gap": rb_rows,
})
