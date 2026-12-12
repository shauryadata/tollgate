"""Step 5.4. The optimizer's curse: planned against delivered quality, and two simple fixes.

The planner solves the LP with predicted quality and cost and expects its plan to deliver the LP
objective. Picking, for every query, the model with the best predicted trade-off favours models whose
quality was overestimated, so the true quality on held-out queries comes out lower. Budgets are 5%,
10% and 25% of GPT-4's mean cost on the fitting rows, spent in predicted dollars.

Two fixes. Each has a strength chosen on the validation fold inside the training split: the strength
with the highest delivered validation quality, averaged over the three budgets (ties go to the weaker fix).
    lower confidence bound   qhat - k se
        group mean: se = s_gj / sqrt(n_g), the standard error of the group mean
        ridge: se = (validation RMSE of model j on task g) / sqrt(n_g). This is an approximation. It
        treats the ridge's estimate for a task type like a mean over that type's n_g training queries.
    shrinkage toward the global mean
        group mean: (n_g mean_g + k global_j) / (n_g + k), a pseudo-count k
        ridge: global_j + (1 - w) (qhat - global_j), a weight w
planned is the objective the planner optimized (adjusted predictions). planned_point is the same plan
valued with the unadjusted predictions. delivered is the plan's true held-out quality. The whole grid of
strengths is also scored on the test split as a sensitivity check. That grid was not used to choose.
The response bank's group-mean routers get the same planned-against-delivered check (base predictor
only) at 25% and 50%, since its cheapest possible plan is 14% of the reference.
Writes results/optimizers_curse.json.
"""

import numpy as np

from tollgate.data import response_bank, routerbench
from tollgate.data.splits import BANK_SEEDS, bank_split
from tollgate.optim import dual
from tollgate.optim.problem import RoutingProblem
from tollgate.paths import CACHE
from tollgate.predict.group_mean import GroupMean
from tollgate.results import Run

SEEDS, PRIMARY = (608, 609, 610, 611, 612), 608
FRACTIONS = (0.05, 0.10, 0.25)
GRIDS = {"lcb": (0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 12.0), "shrink_group": (0.0, 3.0, 10.0, 30.0, 100.0, 300.0),
         "shrink_ridge": (0.0, 0.1, 0.2, 0.3, 0.5, 0.7)}
PREDICTORS = {"task-mean": "tm", "ridge text+task": "rt", "ridge text": "ro"}
BANK_FRACTIONS = (0.25, 0.50)

run = Run(__file__, seeds={"routerbench_splits": SEEDS, "bank_splits": "0..59"})
d = routerbench.load()
Q, C, ev, ref = d.Q, d.C, d.eval_name, d.reference


def plan(Q_adj, Q_point, C_hat, Q_true, C_true, budget, reference=ref) -> dict:
    s = dual.solve(RoutingProblem(Q_adj, C_hat, budget, reference=reference))
    x = s.x
    out = {"planned": float((Q_adj * x).sum(1).mean()), "planned_point": float((Q_point * x).sum(1).mean()),
           "delivered": float((Q_true * x).sum(1).mean()), "planned_cost": float((C_hat * x).sum(1).mean()),
           "delivered_cost": float((C_true * x).sum(1).mean()), "budget": float(budget)}
    out["gap"] = out["planned"] - out["delivered"]
    out["gap_point"] = out["planned_point"] - out["delivered"]
    out["overspend_pct"] = 100 * (out["delivered_cost"] / budget - 1)
    out["shares"] = x.mean(0).round(6).tolist()
    return out


def adjusted(key: str, fix: str, k: float, part: dict) -> np.ndarray:
    """Predicted quality after a fix of strength k, for one part (validation or test) of a split."""
    q, n = part["Q"], part["n"][:, None]
    if fix == "none" or k == 0:
        return q
    if fix == "lcb":
        se = part["se"] if key == "tm" else part["sig"] / np.sqrt(np.maximum(n, 1.0))
        return q - k * se
    if key == "tm":
        return np.where(n + k > 0, (n * q + k * part["global"]) / (n + k), q)
    return part["global"] + (1 - k) * (q - part["global"])


def grid(key: str, fix: str) -> tuple:
    if fix == "lcb":
        return GRIDS["lcb"]
    return GRIDS["shrink_group"] if key == "tm" else GRIDS["shrink_ridge"]


def score(ctx, part_name: str, fix: str, k: float) -> dict:
    key, parts, truth, budgets = ctx
    p, (Qt, Ct) = parts[part_name], truth[part_name]
    q_adj = adjusted(key, fix, k, p)
    return {f"{f:g}": plan(q_adj, p["Q"], p["C"], Qt, Ct, f * budgets[part_name]) for f in FRACTIONS}


per_seed = {}
for seed in SEEDS:
    z = np.load(CACHE / f"predictions_seed{seed}.npz")
    tr, te, val = z["tr"], z["te"], z["val"]
    inner, vrows = tr[~val], tr[val]
    budgets = {"validation": C[inner, ref].mean(), "test": C[tr, ref].mean()}
    truth = {"validation": (Q[vrows], C[vrows]), "test": (Q[te], C[te])}
    rec = {"oracle": {f"{f:g}": plan(Q[te], Q[te], C[te], Q[te], C[te], f * budgets["test"]) for f in FRACTIONS}}
    for label, key in PREDICTORS.items():
        parts = {"test": {"Q": z[f"{key}_Qh"], "C": z[f"{key}_Ch"], "n": z["tm_n"]},
                 "validation": {"Q": z[f"{key}_Qv"], "C": z[f"{key}_Cv"], "n": z["tm_n_v"]}}
        if key == "tm":
            parts["test"].update(se=z["tm_se"], **{"global": z["tm_qglobal"]})
            parts["validation"].update(se=z["tm_se_v"], **{"global": z["tm_qglobal_v"]})
        else:
            parts["test"].update(sig=z[f"{key}_sig"], **{"global": z[f"{key}_ybar"]})
            parts["validation"].update(sig=z[f"{key}_sig_v"], **{"global": z[f"{key}_ybar_v"]})

        ctx = (key, parts, truth, budgets)
        out = {"base": score(ctx, "test", "none", 0.0)}
        for fix in ("lcb", "shrink"):
            val_scores = {k: score(ctx, "validation", fix, k) for k in grid(key, fix)}
            mean_val = {k: float(np.mean([v["delivered"] for v in s.values()])) for k, s in val_scores.items()}
            chosen = max(grid(key, fix), key=lambda k: (round(mean_val[k], 12), -k))
            test_grid = {f"{k:g}": score(ctx, "test", fix, k) for k in grid(key, fix)}
            out[fix] = {"strength": chosen, "validation_mean_delivered": {f"{k:g}": v for k, v in mean_val.items()},
                        "result": test_grid[f"{chosen:g}"], "test_grid": test_grid}
        rec[label] = out
    per_seed[str(seed)] = rec
    print(seed, {lab: {f: round(rec[lab]["base"][f]["gap"], 4) for f in ("0.05", "0.25")} for lab in PREDICTORS},
          {lab: (rec[lab]["lcb"]["strength"], rec[lab]["shrink"]["strength"]) for lab in PREDICTORS})


def across(label: str, fix: str, f: str, field: str) -> dict:
    vals = np.array([(per_seed[str(s)][label]["base"] if fix == "base" else per_seed[str(s)][label][fix]["result"])
                     [f][field] for s in SEEDS])
    return {"mean": float(vals.mean()), "std": float(vals.std(ddof=1)), "min": float(vals.min()),
            "max": float(vals.max())}


FIELDS = ("planned", "planned_point", "delivered", "gap", "gap_point", "delivered_cost", "overspend_pct")
summary = {}
for label in PREDICTORS:
    summary[label] = {}
    for f in (f"{x:g}" for x in FRACTIONS):
        row = {"base": {k: across(label, "base", f, k) for k in FIELDS}}
        for fix in ("lcb", "shrink"):
            change_d = [per_seed[str(s)][label][fix]["result"][f]["delivered"] - per_seed[str(s)][label]["base"][f]
                        ["delivered"] for s in SEEDS]
            change_g = [per_seed[str(s)][label][fix]["result"][f]["gap"] - per_seed[str(s)][label]["base"][f]["gap"]
                        for s in SEEDS]
            row[fix] = {k: across(label, fix, f, k) for k in FIELDS}
            row[fix]["strengths_chosen"] = [per_seed[str(s)][label][fix]["strength"] for s in SEEDS]
            row[fix]["delivered_change"] = {"mean": float(np.mean(change_d)), "std": float(np.std(change_d, ddof=1)),
                                            "seeds_improved": int(np.sum(np.array(change_d) > 1e-12)),
                                            "seeds_worse": int(np.sum(np.array(change_d) < -1e-12))}
            row[fix]["gap_change"] = {"mean": float(np.mean(change_g)), "std": float(np.std(change_g, ddof=1))}
        summary[label][f] = row

# Response bank, base group-mean predictors, 60 splits and the cold start.
bank, cal = response_bank.load("eval"), response_bank.load("cal")
bref = bank.models.index(response_bank.REFERENCE)
bank_rows = {lab: {f"{f:g}": [] for f in BANK_FRACTIONS} for lab in ("family", "category")}
for seed in BANK_SEEDS:
    fit = bank_split(bank.family, seed)
    ho = ~fit
    for lab, keys in (("family", bank.family), ("category", bank.category)):
        Qh, Ch = GroupMean().fit(keys[fit], bank.Q[fit], bank.C[fit]).predict(keys[ho])
        for f in BANK_FRACTIONS:
            r = plan(Qh, Qh, Ch, bank.Q[ho], bank.C[ho], f * bank.C[fit, bref].mean(), reference=bref)
            bank_rows[lab][f"{f:g}"].append(r)
bank_summary = {lab: {f: {k: {"mean": float(np.mean([r[k] for r in rows])), "p5": float(np.percentile(
    [r[k] for r in rows], 5)), "p95": float(np.percentile([r[k] for r in rows], 95))} for k in
    ("planned", "delivered", "gap", "delivered_cost")} for f, rows in by_f.items()} for lab, by_f in bank_rows.items()}
cold = {}
for lab, (kc, ke) in (("family", (cal.family, bank.family)), ("category", (cal.category, bank.category))):
    Qh, Ch = GroupMean().fit(kc, cal.Q, cal.C).predict(ke)
    cold[lab] = {f"{f:g}": plan(Qh, Qh, Ch, bank.Q, bank.C, f * cal.C[:, bref].mean(), reference=bref)
                 for f in (*BANK_FRACTIONS, 1.0)}

# The cold start has no validation fold to choose a strength, so the fixes are only scored over the grid.
cold_grid = {}
for lab, (kc, ke) in (("family", (cal.family, bank.family)), ("category", (cal.category, bank.category))):
    gm = GroupMean().fit(kc, cal.Q, cal.C)
    Qh, Ch = gm.predict(ke)
    se = gm.standard_error(ke)
    budget = 0.5 * cal.C[:, bref].mean()
    cold_grid[lab] = {
        "lcb": {f"{k:g}": plan(Qh - k * se, Qh, Ch, bank.Q, bank.C, budget, reference=bref) for k in GRIDS["lcb"]},
        "shrink": {f"{k:g}": plan(gm.predict(ke, shrink=k)[0], Qh, Ch, bank.Q, bank.C, budget, reference=bref)
                   for k in GRIDS["shrink_group"]}}

for label in PREDICTORS:
    for f in ("0.05", "0.1", "0.25"):
        r = summary[label][f]
        print(f"{label:16s} {f:5s} gap {r['base']['gap']['mean']:.4f} -> lcb {r['lcb']['gap']['mean']:.4f} "
              f"shrink {r['shrink']['gap']['mean']:.4f}; delivered change lcb "
              f"{r['lcb']['delivered_change']['mean']:+.4f} shrink {r['shrink']['delivered_change']['mean']:+.4f}")
run.write("optimizers_curse", {
    "description": "Step 5.4: planned against delivered quality on held-out queries. Quality as a fraction "
                   "(0.01 = 1 point). gap = planned - delivered. Budgets are fractions of GPT-4's mean cost on "
                   "the fitting rows. Fix strengths chosen on the validation fold. summary gives the mean, std, "
                   "min and max over split seeds 608 to 612. bank: response bank group-mean routers, base "
                   "predictor only, over 60 splits and in the cold start. shares follow the order in models. "
                   "cold_start_fix_grid_at_50pct scores the fixes over the whole grid, with no strength chosen.",
    "fractions": FRACTIONS, "grids": GRIDS, "primary_seed": PRIMARY, "models": list(d.models),
    "summary": summary, "primary": per_seed[str(PRIMARY)], "seeds": per_seed,
    "bank": {"models": bank.models, "splits": len(BANK_SEEDS), "sixty_splits": bank_summary, "cold_start": cold,
             "cold_start_fix_grid_at_50pct": cold_grid},
})
