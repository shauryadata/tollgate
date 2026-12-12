"""Step 2. Reproduce the feasibility numbers before any refactor.

Same seeds and split logic as the feasibility scripts (feas_rb.py, feas_rb_lp.py, feas_rb_cap.py,
feas_bank.py, verify.py, verify_bank2.py). All computations go through `tollgate.legacy`, a verbatim
port that works in raw dollars with the original tie-breaking.
Writes results/reproduction.json and caches the primary-split predictions in data/cache.
"""

import time

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.preprocessing import OneHotEncoder

from tollgate import legacy as L
from tollgate.data import response_bank, routerbench
from tollgate.data.splits import bank_split, routerbench_split
from tollgate.paths import CACHE
from tollgate.results import Run

QUALITY_TOL, SAVING_TOL, REL_TOL = 0.002, 1.5, 0.005
run = Run(__file__, seeds={"routerbench_split": 608, "lp_subsample_and_order": 608, "verify_bootstrap": 2026,
                           "bank_splits": "0..59"})
t_start = time.time()
obtained, extra = {}, {}

# ---------------- RouterBench: frontiers (feas_rb.py) ----------------
d = routerbench.load()
Q, C, ev, short = d.Q, d.C, d.eval_name, d.short
prompts = np.array([p[:4000] for p in d.prompt], dtype=object)  # rb_prep.py kept 4,000 characters
tr, te = routerbench_split(ev, seed=608)
Qte, Cte = Q[te], C[te]
lams = np.concatenate([[0.0], np.logspace(-1, 7, 240)])
single = np.c_[Cte.mean(0), Qte.mean(0)]
zero_hull = L.upper_envelope(single)
best_j = int(np.argmax(single[:, 1]))
c_best, q_best = single[best_j]


def report(Qh, Ch):
    hull = L.upper_envelope(L.sweep(Qh, Ch, Qte, Cte, lams))
    c_match = L.cost_for_q(hull, q_best)
    out = {"max_q": float(hull[-1, 1]), "cost_at_max_q": float(hull[-1, 0]), "cost_to_match_best_single": c_match,
           "saving_vs_best_single_pct": None if not np.isfinite(c_match) else 100 * (1 - c_match / c_best)}
    for frac in (0.05, 0.10, 0.25, 0.50, 1.00):
        out[f"q_at_{int(frac * 100)}pct_budget"] = L.q_at_cost(hull, frac * c_best)
        out[f"zero_q_at_{int(frac * 100)}pct_budget"] = L.q_at_cost(zero_hull, frac * c_best)
    return out


summary = {"oracle": report(Qte, Cte)}
gq = pd.DataFrame(Q[tr]).groupby(ev[tr]).mean()
gc = pd.DataFrame(C[tr]).groupby(ev[tr]).mean()
glob_q, glob_c = Q[tr].mean(0), C[tr].mean(0)
QhA = np.vstack([gq.loc[t].to_numpy() if t in gq.index else glob_q for t in ev[te]])
ChA = np.vstack([gc.loc[t].to_numpy() if t in gc.index else glob_c for t in ev[te]])
summary["task_mean"] = report(QhA, ChA)

t0 = time.time()
tf = TfidfVectorizer(max_features=60000, ngram_range=(1, 2), min_df=3, sublinear_tf=True)
Xtxt_tr, Xtxt_te = tf.fit_transform(prompts[tr]), None
Xtxt_te = tf.transform(prompts[te])
oh = OneHotEncoder(handle_unknown="ignore")
Xt_tr, Xt_te = oh.fit_transform(ev[tr].reshape(-1, 1)), oh.transform(ev[te].reshape(-1, 1))
lengths = np.array([len(p) for p in prompts], dtype=float)
ln = lambda ix: sparse.csr_matrix(np.log1p(lengths[ix]).reshape(-1, 1) / 10.0)  # noqa: E731
XB_tr = sparse.hstack([Xtxt_tr, Xt_tr, ln(tr)]).tocsr()
XB_te = sparse.hstack([Xtxt_te, Xt_te, ln(te)]).tocsr()
rq = Ridge(alpha=1.0, solver="sparse_cg", random_state=0).fit(XB_tr, Q[tr])
rc = Ridge(alpha=1.0, solver="sparse_cg", random_state=0).fit(XB_tr, np.log(C[tr]))
QhB, ChB = np.clip(rq.predict(XB_te), 0, 1), np.exp(rc.predict(XB_te))
summary["ridge_text_task"] = report(QhB, ChB)
XC_tr, XC_te = sparse.hstack([Xtxt_tr, ln(tr)]).tocsr(), sparse.hstack([Xtxt_te, ln(te)]).tocsr()
rq2 = Ridge(alpha=1.0, solver="sparse_cg", random_state=0).fit(XC_tr, Q[tr])
rc2 = Ridge(alpha=1.0, solver="sparse_cg", random_state=0).fit(XC_tr, np.log(C[tr]))
QhC, ChC = np.clip(rq2.predict(XC_te), 0, 1), np.exp(rc2.predict(XC_te))
summary["ridge_text_only"] = report(QhC, ChC)
extra["ridge_seconds"] = round(time.time() - t0, 1)
extra["ridge_rmse_per_model"] = np.sqrt(((QhB - Qte) ** 2).mean(0)).round(4).tolist()
extra["task_mean_rmse_per_model"] = np.sqrt(((QhA - Qte) ** 2).mean(0)).round(4).tolist()
CACHE.mkdir(parents=True, exist_ok=True)
np.savez_compressed(CACHE / "feasibility_preds_seed608.npz", te=te, QhA=QhA, ChA=ChA, QhB=QhB, ChB=ChB,
                    QhC=QhC, ChC=ChC)

obtained.update({
    "rb_test_size": len(te), "gpt4_quality": q_best, "gpt4_cost": c_best,
    "oracle_max_q": summary["oracle"]["max_q"], "oracle_cost_at_max_q": summary["oracle"]["cost_at_max_q"],
    "oracle_cost_match_gpt4": summary["oracle"]["cost_to_match_best_single"],
    "oracle_saving_pct": summary["oracle"]["saving_vs_best_single_pct"],
    "task_router_saving_pct": summary["task_mean"]["saving_vs_best_single_pct"],
    "task_router_q_25": summary["task_mean"]["q_at_25pct_budget"],
    "single_mix_q_25": summary["task_mean"]["zero_q_at_25pct_budget"],
    "ridge_text_task_max_q": summary["ridge_text_task"]["max_q"],
})

# ---------------- RouterBench: LP against the dual rule (feas_rb_lp.py) ----------------
rng = np.random.default_rng(608)
sub = rng.choice(len(te), size=3000, replace=False)
Qs, Cs = Qte[sub], Cte[sub]
n, M = Qs.shape
c_gpt4 = Cs[:, 5].mean()
lp_rows = []
for frac in (0.02, 0.05, 0.10, 0.25):
    B = frac * c_gpt4
    t0 = time.time()
    res, X = L.solve_lp(Qs, Cs, B)
    t_lp = time.time() - t0
    lam_lp = -res.ineqlin.marginals[0]
    t0 = time.time()
    lam = L.lam_for_budget(Qs, Cs, B)
    a = L.dual_assign(Qs, Cs, lam)
    t_dual = time.time() - t0
    cd, qd = L.realized(a, Qs, Cs)
    lp_rows.append(dict(
        budget_frac=frac, B=B, lp_obj=-res.fun, lp_lambda=lam_lp, bisect_lambda=lam,
        dual_bound_at_lp_lambda=lam_lp * B + np.max(Qs - lam_lp * Cs, axis=1).mean(),
        dual_rule_q=qd, dual_rule_cost=cd, gap_lp_minus_rule=-res.fun - qd,
        fractional_queries=int(((X > 1e-7) & (X < 1 - 1e-7)).any(1).sum()),
        lp_seconds=round(t_lp, 3), dual_seconds=round(t_dual, 4)))
obtained.update({"lp_obj_2pct": lp_rows[0]["lp_obj"], "lp_obj_5pct": lp_rows[1]["lp_obj"],
                 "lp_price_2pct_raw": lp_rows[0]["lp_lambda"], "lp_price_5pct_raw": lp_rows[1]["lp_lambda"]})

B = 0.05 * c_gpt4
res, X = L.solve_lp(Qs, Cs, B)
f_star = -res.fun
lam_sg, best = 0.0, np.inf
for k in range(1, 401):
    a = L.dual_assign(Qs, Cs, lam_sg)
    g = lam_sg * B + (Qs[np.arange(n), a] - lam_sg * Cs[np.arange(n), a]).mean()
    best = min(best, g)
    lam_sg = max(0.0, lam_sg - (2e7 / np.sqrt(k)) * (B - Cs[np.arange(n), a].mean()))
extra["subgradient_400_raw"] = {"f_star": f_star, "best_dual": best, "gap": best - f_star}

# ---------------- RouterBench: caps against tuned greedy (feas_rb_cap.py) ----------------
order = rng.permutation(n)
caps = np.full(M, 0.25)
caps[5] = 0.10
cap_rows = []
for name, (Qm, Cm) in {"task-mean": (QhA[sub], ChA[sub]), "ridge text+task": (QhB[sub], ChB[sub])}.items():
    for frac in (0.05, 0.10, 0.25):
        B = frac * c_gpt4
        res, X = L.solve_lp(Qm, Cm, B, caps)
        a_lp = X.argmax(1)
        c_lp, q_lp = L.realized(a_lp, Qs, Cs)
        a_g, _ = L.greedy_tuned(Qm, Cm, B, caps, order)
        c_g, q_g = L.realized(a_g, Qs, Cs)
        duals = -res.ineqlin.marginals
        cap_rows.append(dict(predictor=name, budget_frac=frac, lp_q=q_lp, greedy_q=q_g, lp_minus_greedy_q=q_lp - q_g,
                             lp_cost_over_B=c_lp / B, greedy_cost_over_B=c_g / B,
                             binding=[short[j] for j in range(M) if duals[1 + j] > 1e-9]))

# ---------------- RouterBench: independent re-check and bootstrap (verify.py) ----------------
vrng = np.random.default_rng(2026)
long_tr = pd.DataFrame({"task": np.repeat(ev[tr], M), "model": np.tile(short, len(tr)),
                        "q": Q[tr].ravel(), "c": C[tr].ravel()})
means = long_tr.groupby(["task", "model"])[["q", "c"]].mean().reset_index()
col = {m: j for j, m in enumerate(short)}
A = []
for lam in lams:
    s = means.assign(score=means.q - lam * means.c - 1e-12 * means.c)
    choice = s.loc[s.groupby("task")["score"].idxmax()].set_index("task")["model"]
    A.append([col[choice.get(t, "gpt-4-1106-preview")] for t in ev[te]])
A = np.array(A)
rq_all, rc_all = Qte[np.arange(len(te))[None, :], A], Cte[np.arange(len(te))[None, :], A]


def vstats(ix):
    sg = np.c_[Cte[ix].mean(0), Qte[ix].mean(0)]
    bj = sg[:, 1].argmax()
    pol = np.c_[rc_all[:, ix].mean(1), rq_all[:, ix].mean(1)]
    cm = L.min_cost_mix(pol, sg[bj, 1])
    return dict(saving_pct=100 * (1 - cm / sg[bj, 0]), router_q_25=L.max_q_mix(pol, 0.25 * sg[bj, 0]),
                zero_q_25=L.max_q_mix(sg, 0.25 * sg[bj, 0]))


full = vstats(np.arange(len(te)))
bs = [vstats(vrng.integers(0, len(te), len(te))) for _ in range(300)]
sv = np.array([b["saving_pct"] for b in bs])
gain = np.array([b["router_q_25"] - b["zero_q_25"] for b in bs])
extra["verify_py"] = {
    "saving_pct": full["saving_pct"], "router_q_25": full["router_q_25"], "zero_q_25": full["zero_q_25"],
    "bootstrap_reps": 300, "share_infeasible": float(np.mean(~np.isfinite(sv))),
    "saving_ci_all_reps": [float(np.percentile(sv, 2.5)), float(np.percentile(sv, 97.5))],
    "saving_ci_feasible_reps": [float(np.percentile(sv[np.isfinite(sv)], 2.5)),
                                float(np.percentile(sv[np.isfinite(sv)], 97.5))],
    "gain25_ci_points": [100 * float(np.percentile(gain, 2.5)), 100 * float(np.percentile(gain, 97.5))],
}

# ---------------- Response bank: 60 splits with a fixed reference (verify_bank2.py) ----------------
bank = response_bank.load("eval")
Qb, Cb, fam, bm = bank.Q, bank.C, bank.family, bank.models
ref = bm.index("deepseek-v4-pro")
fams = np.unique(fam)
blams = np.concatenate([[0.0], np.logspace(-2, 7, 300)])
olams = np.concatenate([[0.0], np.logspace(-2, 7, 120)])
rows = []
for seed in range(60):
    fit = bank_split(fam, seed)
    ho = ~fit
    nh = ho.sum()
    mq = np.array([Qb[fit & (fam == f)].mean(0) for f in fams])
    mc = np.array([Cb[fit & (fam == f)].mean(0) for f in fams])
    fi = np.searchsorted(fams, fam[ho])
    Qh_, Ch_ = Qb[ho], Cb[ho]
    pol = []
    for lam in blams:
        pick = (mq - lam * mc - 1e-12 * mc).argmax(1)[fi]
        pol.append((Ch_[np.arange(nh), pick].mean(), Qh_[np.arange(nh), pick].mean()))
    pol = np.array(pol)
    sg = np.c_[Ch_.mean(0), Qh_.mean(0)]
    cr, qr = sg[ref]
    opol = []
    for lam in olams:
        a = (Qh_ - lam * Ch_ - 1e-12 * Ch_).argmax(1)
        opol.append((Ch_[np.arange(nh), a].mean(), Qh_[np.arange(nh), a].mean()))
    rows.append(dict(q_ref=qr, c_ref=cr, router_q_half=L.max_q_mix(pol, 0.5 * cr),
                     single_mix_q_half=L.max_q_mix(sg, 0.5 * cr), router_q_same_cost=L.max_q_mix(pol, cr),
                     cost_exact=L.min_cost_mix(pol, qr), cost_minus_half_pt=L.min_cost_mix(pol, qr - 0.005),
                     oracle_q=Qh_.max(1).mean(), oracle_cost_match=L.min_cost_mix(np.array(opol), qr)))
R = pd.DataFrame(rows)
hp = 100 * (1 - R.cost_minus_half_pt / R.c_ref)
obtained.update({
    "bank_ref_q": R.q_ref.mean(), "bank_ref_cost": R.c_ref.mean(), "bank_router_q_half": R.router_q_half.mean(),
    "bank_single_mix_q_half": R.single_mix_q_half.mean(), "bank_oracle_q": R.oracle_q.mean(),
    "bank_oracle_saving_pct": float((100 * (1 - R.oracle_cost_match / R.c_ref)).mean()),
})
extra["verify_bank2"] = {
    "shortfall_half_points_mean": float(100 * (R.q_ref - R.router_q_half).mean()),
    "exact_match_feasible_share": float(np.isfinite(R.cost_exact).mean()),
    "saving_half_point_lower_median_pct": float(hp.median()),
    "saving_half_point_lower_p5_p95": [float(hp.quantile(0.05)), float(hp.quantile(0.95))],
    "binomial_se_quality": float(np.sqrt(0.87 * 0.13 / nh)), "heldout_tasks_per_split": int(nh),
}

# ---------------- Response bank: cold start from the 256 calibration tasks (feas_bank.py) ----------------
cal = response_bank.load("cal")
single_e = np.c_[Cb.mean(0), Qb.mean(0)]
zero_e = L.upper_envelope(single_e)
q_ref_e, c_ref_e = single_e[ref, 1], single_e[ref, 0]
cold = {}
for label, keys_cal, keys_ev in (("family", cal.family, bank.family), ("category", cal.category, bank.category)):
    gq_ = pd.DataFrame(cal.Q).groupby(keys_cal).mean()
    gc_ = pd.DataFrame(cal.C).groupby(keys_cal).mean()
    Qh_ = np.vstack([gq_.loc[k].to_numpy() if k in gq_.index else cal.Q.mean(0) for k in keys_ev])
    Ch_ = np.vstack([gc_.loc[k].to_numpy() if k in gc_.index else cal.C.mean(0) for k in keys_ev])
    hull = L.upper_envelope(L.sweep(Qh_, Ch_, Qb, Cb, blams))
    cold[label] = {"max_q": float(hull[-1, 1]), "cost_at_max_q": float(hull[-1, 0]),
                   "points_below_reference": 100 * (q_ref_e - hull[-1, 1]),
                   "cost_share_of_reference_pct": 100 * hull[-1, 0] / c_ref_e}
extra["cold_start"] = cold

# ---------------- Expected against obtained ----------------
EXPECTED = [
    ("rb_test_size", "RouterBench test size", 10950, "exact"),
    ("gpt4_quality", "GPT-4 on test, quality", 0.7833, "quality"),
    ("gpt4_cost", "GPT-4 on test, cost ($ per query)", 0.003298, "relative"),
    ("oracle_max_q", "Oracle max quality", 0.9142, "quality"),
    ("oracle_cost_at_max_q", "Oracle cost at max quality ($)", 0.000231, "relative"),
    ("oracle_cost_match_gpt4", "Oracle cost to match GPT-4 quality ($)", 7.325e-05, "relative"),
    ("oracle_saving_pct", "Oracle saving at GPT-4 quality (%)", 97.8, "saving"),
    ("task_router_saving_pct", "Task-type router saving at GPT-4 quality (%)", 30.4, "saving"),
    ("task_router_q_25", "Task-type router quality at 25% of GPT-4 cost", 0.7561, "quality"),
    ("single_mix_q_25", "Mix of single models at 25% of GPT-4 cost", 0.6767, "quality"),
    ("ridge_text_task_max_q", "Ridge text plus task router, max quality", 0.744, "quality"),
    ("lp_obj_2pct", "LP optimum at 2% budget (3,000 queries)", 0.739769, "quality"),
    ("lp_obj_5pct", "LP optimum at 5% budget (3,000 queries)", 0.904202, "quality"),
    ("lp_price_2pct_raw", "Budget shadow price at 2% (quality per $)", 6729.48, "relative"),
    ("lp_price_5pct_raw", "Budget shadow price at 5% (quality per $)", 93.00, "relative"),
    ("bank_ref_q", "Bank reference deepseek-v4-pro quality (60 splits)", 0.8718, "quality"),
    ("bank_ref_cost", "Bank reference cost ($ per task)", 0.00399, "relative"),
    ("bank_router_q_half", "Family router at half the reference cost", 0.8697, "quality"),
    ("bank_single_mix_q_half", "Mix of single models at half the reference cost", 0.8546, "quality"),
    ("bank_oracle_q", "Bank oracle quality", 0.9376, "quality"),
    ("bank_oracle_saving_pct", "Bank oracle saving at reference quality (%)", 85.7, "saving"),
]
TOL = {"exact": 0, "quality": QUALITY_TOL, "saving": SAVING_TOL}
table = []
for key, label, exp, kind in EXPECTED:
    got = float(obtained[key])
    diff = got - exp
    tol = TOL.get(kind, REL_TOL * abs(exp))
    table.append(dict(key=key, quantity=label, expected=exp, obtained=got, difference=diff, tolerance=tol,
                      tolerance_kind=kind, within_tolerance=bool(abs(diff) <= tol)))
    print(f"{'ok ' if abs(diff) <= tol else 'OFF'} {label:58s} expected {exp:<12g} obtained {got:.6g}")

run.write("reproduction", {
    "description": "Step 2: feasibility numbers recomputed with the same seeds and split logic.",
    "tolerances": {"quality": QUALITY_TOL, "saving_points": SAVING_TOL, "relative_for_costs_and_prices": REL_TOL},
    "all_within_tolerance": all(r["within_tolerance"] for r in table),
    "rows": table, "routerbench_summary": summary,
    "routerbench_single_models": {short[j]: {"cost": single[j, 0], "quality": single[j, 1]} for j in range(M)},
    "routerbench_split": {"train": len(tr), "test": len(te)},
    "lp_vs_dual_3000": lp_rows, "caps_vs_greedy_3000": cap_rows, "bank_60_split_means": R.mean().to_dict(),
    "extra": extra, "total_seconds": round(time.time() - t_start, 1),
})
