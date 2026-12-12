"""Step 5.2 and 5.3 on the LLM Routing Response Bank, under two protocols.

60 splits (as verify_bank2.py): in each split 30% of each family fits the group means and the other 70%
is held out. deepseek-v4-pro is the fixed reference. Group-mean routers by family and by category.
Cold start (the bank's own design): fit on the 256 calibration tasks, score on all 13,059 evaluation
tasks. The cheapest possible plan costs about 14% of the reference, so budgets start at 25%.
Writes results/bank.json.
"""

import numpy as np

from tollgate.data import response_bank
from tollgate.data.splits import BANK_FIT_FRACTION, BANK_SEEDS, bank_split
from tollgate.evaluate import frontier
from tollgate.optim import dual
from tollgate.predict.group_mean import GroupMean
from tollgate.results import Run

SPLITS = BANK_SEEDS
FRACTIONS = (0.25, 0.50, 1.00)
GRID = np.geomspace(0.15, 1.5, 40)  # budget as a fraction of the reference cost, for the figure
run = Run(__file__, seeds={"bank_splits": "0..59"})
bank, cal = response_bank.load("eval"), response_bank.load("cal")
Q, C, names = bank.Q, bank.C, bank.models
ref = names.index(response_bank.REFERENCE)
keys = {"family": bank.family, "category": bank.category}
KEYS = ("max_quality", "saving_at_reference_quality_pct", "saving_at_0.5_points_below_pct", "quality_at_25pct",
        "quality_at_50pct", "single_mix_quality_at_50pct", "gain_over_single_mix_at_50pct", "quality_at_100pct")


def evaluate(Qh, Ch, Qt, Ct):
    single = np.c_[Ct.mean(0), Qt.mean(0)]
    hull = frontier.upper_envelope(frontier.points(frontier.assignments(Qh, Ch, ref), Qt, Ct))
    s = frontier.summary(hull, single, ref, fractions=FRACTIONS)
    curve = [frontier.q_at_cost(hull, g * single[ref, 0]) for g in GRID]
    return s, curve, hull, single


split_rows, curves = [], {k: [] for k in ("family", "category", "oracle", "single_mix")}
single_points = []
for seed in SPLITS:
    fit = bank_split(bank.family, seed)
    ho = ~fit
    rec = {"split": seed, "held_out": int(ho.sum())}
    for label, k in keys.items():
        Qh, Ch = GroupMean().fit(k[fit], Q[fit], C[fit]).predict(k[ho])
        s, curve, _, single = evaluate(Qh, Ch, Q[ho], C[ho])
        rec[label] = s
        curves[label].append(curve)
    s, curve, _, single = evaluate(Q[ho], C[ho], Q[ho], C[ho])
    rec["oracle"] = s
    curves["oracle"].append(curve)
    zero = frontier.upper_envelope(single)
    single_points.append(np.c_[single[:, 0] / single[ref, 0], single[:, 1]])
    curves["single_mix"].append([frontier.q_at_cost(zero, g * single[ref, 0]) for g in GRID])
    split_rows.append(rec)


def agg(label: str, key: str) -> dict:
    vals = np.array([np.nan if r[label][key] is None else r[label][key] for r in split_rows], float)
    ok = vals[np.isfinite(vals)]
    return {"mean": float(ok.mean()) if len(ok) else None, "median": float(np.median(ok)) if len(ok) else None,
            "p5": float(np.percentile(ok, 5)) if len(ok) else None,
            "p95": float(np.percentile(ok, 95)) if len(ok) else None, "share_defined": float(len(ok) / len(vals))}


sixty = {label: {key: agg(label, key) for key in KEYS} for label in ("family", "category", "oracle")}
sixty["reference_quality_mean"] = float(np.mean([r["family"]["reference_quality"] for r in split_rows]))
sixty["reference_cost_mean"] = float(np.mean([r["family"]["reference_cost"] for r in split_rows]))
sixty["shortfall_at_half_cost_points_mean"] = {
    label: float(100 * np.mean([r[label]["reference_quality"] - r[label]["quality_at_50pct"] for r in split_rows]))
    for label in ("family", "category")}
curve_summary = {label: {"mean": np.nanmean(np.array(v, float), 0), "p5": np.nanpercentile(np.array(v, float), 5, 0),
                         "p95": np.nanpercentile(np.array(v, float), 95, 0)} for label, v in curves.items()}
mean_single = np.mean(single_points, 0)
curve_summary["single_models_mean"] = {name: {"cost_fraction_of_reference": float(mean_single[j, 0]),
                                              "quality": float(mean_single[j, 1])} for j, name in enumerate(names)}

cold = {}
for label, (k_cal, k_ev) in {"family": (cal.family, bank.family), "category": (cal.category, bank.category)}.items():
    Qh, Ch = GroupMean().fit(k_cal, cal.Q, cal.C).predict(k_ev)
    s, _, hull, single = evaluate(Qh, Ch, Q, C)
    cold[label] = {**s, "envelope": hull}
s, _, hull, single = evaluate(Q, C, Q, C)
cold["oracle"] = {**s, "envelope": hull}
cold["single_models"] = {name: {"cost": single[j, 0], "quality": single[j, 1]} for j, name in enumerate(names)}

# Why the cold-start family router tops out below the best single model. At price 0 each family goes to the
# model with the best calibration mean, and a tie goes to the cheaper model.
gm = GroupMean().fit(cal.family, cal.Q, cal.C)
Qh, Ch = gm.predict(bank.family)
a0 = dual.assign(Qh, Ch / Ch[:, ref].mean(), 0.0)
diagnosis = {}
for fam in gm.groups:
    i, m = gm.groups.get_loc(fam), bank.family == fam
    top = np.flatnonzero(gm.q[i] >= gm.q[i].max() - 1e-12)
    diagnosis[str(fam)] = {
        "calibration_tasks": int(gm.n[i]), "evaluation_tasks": int(m.sum()),
        "calibration_quality": dict(zip(names, gm.q[i].tolist(), strict=True)),
        "evaluation_quality": dict(zip(names, Q[m].mean(0).tolist(), strict=True)),
        "tied_at_top_in_calibration": [names[j] for j in top],
        "chosen_at_price_0": names[int(np.bincount(a0[m]).argmax())],
        "best_in_evaluation": names[int(Q[m].mean(0).argmax())]}
cold["family_router_at_price_0"] = {"quality": float(Q[np.arange(len(a0)), a0].mean()), "by_family": diagnosis}
cold["single_mix_envelope"] = frontier.upper_envelope(single)

for label in ("family", "category", "oracle"):
    a = sixty[label]
    print(f"60 splits {label:9s} q@50% {a['quality_at_50pct']['mean']:.4f} single@50% "
          f"{a['single_mix_quality_at_50pct']['mean']:.4f} saving@-0.5pt median "
          f"{a['saving_at_0.5_points_below_pct']['median']} exact-match share "
          f"{a['saving_at_reference_quality_pct']['share_defined']:.3f}")
for label in ("family", "category", "oracle"):
    print(f"cold start {label:9s} max q {cold[label]['max_quality']:.5f} at ${cold[label]['cost_at_max_quality']:.6f}, "
          f"q@50% {cold[label]['quality_at_50pct']}")
run.write("bank", {
    "description": "Step 5.2 and 5.3 on the response bank. sixty_splits: mean, median and 5th to 95th percentiles "
                   "over 60 random fit/held-out splits (30% of each family fits). cold_start: fit on the 256 "
                   "calibration tasks, score on all 13,059 evaluation tasks. Reference deepseek-v4-pro. "
                   "curves: quality of the envelope at budget fractions GRID of the reference cost, over splits.",
    "reference_model": names[ref], "fit_fraction": BANK_FIT_FRACTION, "calibration_tasks": len(cal.Q),
    "evaluation_tasks": len(Q), "fractions": FRACTIONS, "sixty_splits": sixty, "cold_start": cold,
    "curve_grid_fraction_of_reference": GRID, "curves_60_splits": curve_summary, "splits": split_rows,
})
