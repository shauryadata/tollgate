"""Step 4.8. Infeasible problems are caught up front with a clear message.

The feasible set is empty exactly when the budget is below the cheapest plan (every query on its
cheapest model), or, with caps, when the caps add up to less than 1 or the cheapest plan that respects
them costs more than the budget. Each case is checked against HiGHS run directly on the same LP, which
must also report it infeasible, and the boundary case (budget equal to the floor) must solve.
Writes results/infeasibility.json.
"""

import numpy as np
from scipy.optimize import linprog

from tollgate.evaluate import instances
from tollgate.optim import dual, lp
from tollgate.optim.problem import InfeasibleError, RoutingProblem
from tollgate.results import Run

run = Run(__file__, seeds={"subsample": instances.SUBSAMPLE_SEED, "routerbench_split": 608})
base = instances.problem(3000, 0.05, "oracle")
Q, C, ref = base.Q, base.C, base.reference
floor = base.min_mean_cost()


def raw_highs_status(p: RoutingProblem) -> str:
    """Status from HiGHS on the same LP, without the up-front check."""
    A_eq, A_ub, b_ub = lp.constraint_matrices(p)
    res = linprog(-p.Q.ravel() / p.N, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=np.ones(p.N), bounds=(0, None),
                  method="highs")
    return {0: "optimal", 2: "infeasible"}.get(res.status, f"status {res.status}: {res.message}")


caps_tight = np.full(base.M, 0.05)
cheap = np.argsort(C.mean(0))[:3]
caps_expensive_only = np.full(base.M, 1.0)
caps_expensive_only[cheap] = 0.0
floor_capped = RoutingProblem(Q, C, 1.0, caps=caps_expensive_only, reference=ref).min_mean_cost()
cases = [
    ("budget 1% below the cheapest plan", RoutingProblem(Q, C, 0.99 * floor, reference=ref), True),
    ("budget equal to the cheapest plan", RoutingProblem(Q, C, floor, reference=ref), False),
    ("caps adding up to 0.55", RoutingProblem(Q, C, base.budget, caps=caps_tight, reference=ref), True),
    ("three cheapest models capped at 0, budget below the capped floor",
     RoutingProblem(Q, C, 0.9 * floor_capped, caps=caps_expensive_only, reference=ref), True),
    ("three cheapest models capped at 0, budget at the capped floor",
     RoutingProblem(Q, C, floor_capped, caps=caps_expensive_only, reference=ref), False),
]
rows = []
for label, p, expect_infeasible in cases:
    rec = {"case": label, "budget": p.budget, "budget_fraction_of_gpt4": p.b, "expect_infeasible": expect_infeasible,
           "caps_sum": None if p.caps is None else float(p.caps.sum()), "highs_without_check": raw_highs_status(p)}
    try:
        p.check()
        s = lp.solve_highs(p)
        rec.update(caught=False, message=None, objective=s.objective, mean_cost=s.mean_cost)
        if p.caps is None:
            rec["dual_objective"] = dual.solve(p).objective
    except InfeasibleError as e:
        rec.update(caught=True, message=str(e))
    highs_says_infeasible = rec["highs_without_check"] == "infeasible"
    rec["correct"] = rec["caught"] == expect_infeasible and highs_says_infeasible == expect_infeasible
    rows.append(rec)
    outcome = rec["message"] or f"solved, f = {rec['objective']:.6f}"
    print(f"{'ok ' if rec['correct'] else 'BAD'} {label}: {outcome}")

bad_inputs = []
for label, make in (("negative cost", lambda: RoutingProblem(Q, -C, 1.0)),
                    ("shapes differ", lambda: RoutingProblem(Q, C[:, :5], 1.0)),
                    ("cap vector of the wrong length", lambda: RoutingProblem(Q, C, 1.0, caps=np.ones(3)))):
    try:
        make()
        bad_inputs.append({"case": label, "rejected": False, "message": None})
    except ValueError as e:
        bad_inputs.append({"case": label, "rejected": True, "message": str(e)})

summary = {"all_cases_correct": all(r["correct"] for r in rows),
           "all_bad_inputs_rejected": all(b["rejected"] for b in bad_inputs),
           "cheapest_plan_dollars": floor, "cheapest_plan_fraction_of_gpt4": floor / base.unit,
           "capped_floor_dollars": floor_capped}
print(summary)
run.write("infeasibility", {
    "description": "Step 4.8: each case is checked by RoutingProblem.check() and by HiGHS on the same LP without "
                   "that check. 3,000 held-out RouterBench queries, true costs.",
    "summary": summary, "cases": rows, "bad_inputs": bad_inputs,
})
