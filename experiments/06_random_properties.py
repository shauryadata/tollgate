"""Step 4.4. Seeded property checks on random instances.

1. The mean cost of the dual-rule plan never increases as the price rises. Checked on a log grid of
   prices and at exact breakpoints, where queries are tied and the tie rule decides.
2. Without caps, a vertex solution (HiGHS dual simplex) splits at most one query, and so does the
   exact dual solve.
3. With caps, a vertex solution splits at most 1 + K queries, K the number of caps that bind. The
   sharper count is (1 if the budget binds) + K.
Writes results/random_properties.json.
"""

import numpy as np

from tollgate.optim import dual, lp
from tollgate.optim.problem import RoutingProblem
from tollgate.results import Run

SEED, INSTANCES = 608, 400
SIZES, KINDS = (20, 50, 200, 500), ("uniform", "binary", "grouped")
BIND_TOL = 1e-9

run = Run(__file__, seeds={"instances": SEED})
rng = np.random.default_rng(SEED)


def draw(kind: str, n: int, m: int):
    tiers = np.geomspace(0.01, 1.0, m)
    if kind == "grouped":
        g = rng.integers(0, max(2, n // 25), n)
        Qg, Cg = rng.uniform(0, 1, (g.max() + 1, m)), tiers * rng.uniform(0.5, 1.5, (g.max() + 1, m))
        return Qg[g], Cg[g]
    C = tiers * rng.uniform(0.5, 1.5, (n, m))
    Q = rng.integers(0, 2, (n, m)).astype(float) if kind == "binary" else rng.uniform(0, 1, (n, m))
    return Q, C


def breakpoints(Q, C, k: int) -> np.ndarray:
    """Up to k prices at which some query is tied between two models."""
    dq = Q[:, :, None] - Q[:, None, :]
    dc = C[:, :, None] - C[:, None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        lam = (dq / dc).ravel()
    lam = np.unique(lam[np.isfinite(lam) & (lam > 0)])
    return rng.choice(lam, min(k, len(lam)), replace=False) if len(lam) else lam


rows = []
counts = {"monotone_violations": 0, "split_violations_no_caps": 0, "split_violations_caps": 0,
          "sharper_bound_violations": 0, "capped_instances": 0, "capped_infeasible_skipped": 0}
for t in range(INSTANCES):
    kind, n, m = KINDS[t % 3], SIZES[(t // 3) % 4], int(rng.integers(2, 9))
    Q, C = draw(kind, n, m)
    # 1. monotone cost of the rule
    grid = np.sort(np.concatenate([[0.0], np.geomspace(1e-4, 1e4, 300), breakpoints(Q, C, 300)]))
    costs = np.array([dual.plan_cost(C, dual.assign(Q, C, lam)) for lam in grid])
    rises = np.diff(costs)
    monotone = bool((rises <= 1e-15 * costs[:-1]).all())
    counts["monotone_violations"] += not monotone
    # 2. no caps
    rows_idx = np.arange(n)
    floor, top = C.min(1).mean(), C[rows_idx, dual.assign(Q, C, 0.0)].mean()
    frac = rng.uniform(0.05, 0.95)
    p = RoutingProblem(Q, C, floor + frac * (top - floor) if top > floor else 1.5 * floor, reference=0)
    h, d = lp.solve_highs(p, method="highs-ds"), dual.solve(p)
    s_h, s_d = len(h.split_queries()), len(d.split_queries())
    counts["split_violations_no_caps"] += (s_h > 1) + (s_d > 1)
    rec = {"kind": kind, "n": n, "m": m, "monotone": monotone, "prices_checked": len(grid),
           "max_cost_rise": float(rises.max()), "splits_highs": s_h, "splits_dual": s_d}
    # 3. caps: random shares that add up to more than 1, tight enough that some bind
    caps = rng.dirichlet(np.ones(m)) * rng.uniform(1.05, 1.6)
    floor_c = RoutingProblem(Q, C, 1.0, caps=caps, reference=0).min_mean_cost()
    budget_c = floor_c + frac * max(top - floor_c, 0.5 * floor_c)
    pc = RoutingProblem(Q, C, budget_c, caps=caps, reference=0)
    try:
        pc.check()
        hc = lp.solve_highs(pc, method="highs-ds")
    except (ValueError, RuntimeError):
        counts["capped_infeasible_skipped"] += 1
        hc = None
    if hc is not None:
        counts["capped_instances"] += 1
        share = pc.shares(hc.x)
        k_bind = int((share >= caps - BIND_TOL).sum())
        budget_binds = int(pc.mean_cost(hc.x) >= pc.budget * (1 - BIND_TOL))
        splits = len(hc.split_queries())
        counts["split_violations_caps"] += splits > 1 + k_bind
        counts["sharper_bound_violations"] += splits > budget_binds + k_bind
        rec.update({"caps_binding": k_bind, "budget_binds_with_caps": bool(budget_binds), "splits_with_caps": splits})
    rows.append(rec)

capped = [r for r in rows if "splits_with_caps" in r]
summary = {**counts, "instances": len(rows), "all_properties_hold": counts["monotone_violations"] == 0
           and counts["split_violations_no_caps"] == 0 and counts["split_violations_caps"] == 0,
           "max_splits_no_caps": max(max(r["splits_highs"], r["splits_dual"]) for r in rows),
           "max_splits_with_caps": max(r["splits_with_caps"] for r in capped),
           "max_caps_binding": max(r["caps_binding"] for r in capped),
           "instances_with_more_than_one_split_under_caps": sum(r["splits_with_caps"] > 1 for r in capped),
           "prices_checked_total": int(sum(r["prices_checked"] for r in rows))}
print(summary)
run.write("random_properties", {
    "description": "Step 4.4: property checks on seeded random instances (uniform, binary and grouped quality; "
                   "2 to 8 models; 20 to 500 queries). Splits are counted on HiGHS dual-simplex vertex "
                   "solutions with tolerance 1e-9.",
    "summary": summary, "rows": rows,
})
