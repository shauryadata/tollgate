"""Step 5.3. Bootstrap the RouterBench headline numbers, 1,000 resamples of the held-out queries.

Primary split (seed 608). The predictors were fitted on the training split, so their policies are
fixed; only the evaluation sample is resampled, with replacement. Every predictor sees the same
resamples, so differences between predictors are paired.
A resample where the router cannot reach GPT-4's quality has no saving at GPT-4 quality. Intervals
are given two ways: over all resamples with those counted as minus infinity (the convention of the
feasibility RESULTS.md), and over the resamples where the saving exists.
Writes results/bootstrap_routerbench.json.
"""

import numpy as np

from tollgate.data import routerbench
from tollgate.evaluate import frontier
from tollgate.paths import CACHE
from tollgate.results import Run

REPS, SEED, PRIMARY = 1000, 2026, 608
PREDICTORS = {"oracle": None, "task-mean": "tm", "ridge text+task": "rt", "ridge text": "ro"}
KEYS = ("max_quality", "saving_at_reference_quality_pct", "saving_at_0.5_points_below_pct", "quality_at_5pct",
        "quality_at_25pct", "gain_over_single_mix_at_5pct", "gain_over_single_mix_at_10pct",
        "gain_over_single_mix_at_25pct")

run = Run(__file__, seeds={"bootstrap": SEED, "routerbench_split": PRIMARY})
d = routerbench.load()
z = np.load(CACHE / f"predictions_seed{PRIMARY}.npz")
te = z["te"]
Q, C, ref = d.Q[te], d.C[te], d.reference
n = len(te)
rng = np.random.default_rng(SEED)
W = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(REPS)]).astype(float) / n
single_cost, single_q = W @ C, W @ Q
full_single = np.c_[C.mean(0), Q.mean(0)]

draws, point = {}, {}
for label, key in PREDICTORS.items():
    Qh, Ch = (Q, C) if key is None else (z[f"{key}_Qh"], z[f"{key}_Ch"])
    A = frontier.assignments(Qh, Ch, ref)
    pc, pq = frontier.per_query(A, Q, C)
    point[label] = frontier.summary(frontier.upper_envelope(np.c_[pc.mean(1), pq.mean(1)]), full_single, ref)
    cost_r, qual_r = W @ pc.T, W @ pq.T
    rows = []
    for r in range(REPS):
        hull = frontier.upper_envelope(np.c_[cost_r[r], qual_r[r]])
        s = frontier.summary(hull, np.c_[single_cost[r], single_q[r]], ref)
        rows.append([np.nan if s[k] is None else s[k] for k in KEYS])
    draws[label] = np.array(rows)
    print(label, "done")


def interval(vals: np.ndarray, minus_inf_for_missing: bool) -> dict:
    ok = vals[np.isfinite(vals)]
    out = {"share_missing": float(np.mean(~np.isfinite(vals))), "median": float(np.median(ok)) if len(ok) else None,
           "ci95_defined": [float(np.percentile(ok, 2.5)), float(np.percentile(ok, 97.5))] if len(ok) else None}
    if minus_inf_for_missing:
        filled = np.where(np.isfinite(vals), vals, -np.inf)
        lo, hi = np.percentile(filled, 2.5), np.percentile(filled, 97.5)
        out["ci95_all_reps"] = [float(lo) if np.isfinite(lo) else None, float(hi) if np.isfinite(hi) else None]
    return out


stats = {}
for label in PREDICTORS:
    stats[label] = {k: {"point": point[label][k], **interval(draws[label][:, i], k.startswith("saving"))}
                    for i, k in enumerate(KEYS)}
paired = {}
for a, b in (("ridge text+task", "task-mean"), ("ridge text", "task-mean"), ("ridge text", "ridge text+task")):
    for k in ("quality_at_25pct", "max_quality"):
        i = KEYS.index(k)
        diff = draws[a][:, i] - draws[b][:, i]
        paired[f"{a} minus {b}: {k}"] = {"point": point[a][k] - point[b][k],
                                          "ci95": [float(np.percentile(diff, 2.5)), float(np.percentile(diff, 97.5))],
                                          "share_above_zero": float((diff > 0).mean())}
for label in PREDICTORS:
    s = stats[label]["saving_at_reference_quality_pct"]
    print(f"{label:16s} saving {s['point']} CI(all) {s.get('ci95_all_reps')} missing {s['share_missing']:.3f}; "
          f"gain25 {stats[label]['gain_over_single_mix_at_25pct']['ci95_defined']}")
run.write("bootstrap_routerbench", {
    "description": "Step 5.3: 1,000 bootstrap resamples of the 10,950 held-out queries (split seed 608). point is "
                   "the full-sample value, median and ci95_defined use the resamples where the number exists, "
                   "ci95_all_reps counts a missing saving as minus infinity. Gains are quality points as "
                   "fractions (0.08 = 8 points).",
    "reps": REPS, "stats": stats, "paired_differences": paired,
})
