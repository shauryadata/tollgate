"""Step 5.2 and the split-seed part of Step 5.3: held-out frontiers on RouterBench.

For each predictor (task-mean, ridge text+task, ridge text) sweep the price, score each plan on the
held-out queries, and take the upper envelope. Baselines: every single model, the best mix of single
models, and the oracle. The reference is GPT-4 (gpt-4-1106-preview), the best single model.
Split seed 608 is the primary split and gives the frontier points for the figure. Split seeds 608 to
612 give the spread of the headline numbers. Numbers differ slightly from Step 2 (reproduction.json)
because the price grid is finer, ties go to the cheaper model exactly, the ridge vocabulary is
deterministic, and ridge penalties are chosen on a validation fold instead of fixed at 1.
Writes results/frontier_routerbench.json.
"""

import numpy as np

from tollgate import results
from tollgate.data import routerbench
from tollgate.evaluate import frontier
from tollgate.paths import CACHE
from tollgate.results import Run

SEEDS, PRIMARY = (608, 609, 610, 611, 612), 608
PREDICTORS = {"task-mean": "tm", "ridge text+task": "rt", "ridge text": "ro"}
HEADLINE = ("max_quality", "saving_at_reference_quality_pct", "saving_at_0.5_points_below_pct", "quality_at_5pct",
            "quality_at_10pct", "quality_at_25pct", "gain_over_single_mix_at_5pct", "gain_over_single_mix_at_10pct",
            "gain_over_single_mix_at_25pct")

run = Run(__file__, seeds={"routerbench_splits": SEEDS, "primary": PRIMARY})
d = routerbench.load()
Q, C, names = d.Q, d.C, list(d.short)
ref = d.reference
per_seed, primary = {}, {}
for seed in SEEDS:
    z = np.load(CACHE / f"predictions_seed{seed}.npz")
    te = z["te"]
    Qte, Cte = Q[te], C[te]
    single = np.c_[Cte.mean(0), Qte.mean(0)]
    rec = {"best_single_model": names[int(single[:, 1].argmax())]}
    sources = {"oracle": (Qte, Cte)} | {label: (z[f"{k}_Qh"], z[f"{k}_Ch"]) for label, k in PREDICTORS.items()}
    for label, (Qh, Ch) in sources.items():
        pts = frontier.points(frontier.assignments(Qh, Ch, ref), Qte, Cte)
        hull = frontier.upper_envelope(pts)
        rec[label] = frontier.summary(hull, single, ref)
        if seed == PRIMARY:
            primary[label] = {"points": pts, "envelope": hull}
    if seed == PRIMARY:
        primary["single_models"] = {name: {"cost": single[j, 0], "quality": single[j, 1]}
                                    for j, name in enumerate(names)}
        primary["single_mix_envelope"] = frontier.upper_envelope(single)
    per_seed[str(seed)] = rec
    print(seed, {k: round(rec[k]["saving_at_reference_quality_pct"] or float("nan"), 2) for k in sources},
          {k: round(rec[k]["quality_at_25pct"], 4) for k in sources})


def spread(label: str, key: str) -> dict:
    vals = [per_seed[str(s)][label][key] for s in SEEDS]
    ok = np.array([v for v in vals if v is not None], float)
    return {"values": vals, "mean": float(ok.mean()) if len(ok) else None, "std": float(ok.std(ddof=1)) if len(ok) > 1
            else None, "min": float(ok.min()) if len(ok) else None, "max": float(ok.max()) if len(ok) else None,
            "seeds_where_undefined": len(vals) - len(ok)}


seeds_summary = {label: {key: spread(label, key) for key in HEADLINE} for label in ["oracle", *PREDICTORS]}
step2 = results.read("reproduction")["routerbench_summary"]
compare = {label: {"step2": step2[key2], "now": per_seed[str(PRIMARY)][label]}
           for label, key2 in (("oracle", "oracle"), ("task-mean", "task_mean"),
                               ("ridge text+task", "ridge_text_task"), ("ridge text", "ridge_text_only"))}
run.write("frontier_routerbench", {
    "description": "Step 5.2: held-out RouterBench frontiers. Costs are mean dollars per query, quality is mean "
                   "held-out quality. Savings are relative to GPT-4's cost at GPT-4's quality (or 0.5 points "
                   "below it). quality_at_Xpct is the router's envelope at X% of GPT-4's cost; single_mix is "
                   "the best mix of single models at the same cost. Seeds 608 to 612 refit every predictor.",
    "reference_model": names[ref], "price_grid": {"normalized_min": 1e-4, "normalized_max": 1e5,
                                                  "points": len(frontier.PRICES)},
    "primary_seed": PRIMARY, "primary": per_seed[str(PRIMARY)], "primary_curves": primary,
    "seeds": per_seed, "seed_spread": seeds_summary, "compared_with_step2": compare,
})
