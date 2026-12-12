"""Why do the ridge-based numbers differ slightly from the feasibility run when nothing else does?

Part A. Refit with the same features while changing the solver tolerance and the BLAS thread count.
Part B. TfidfVectorizer(max_features=60000) keeps the most frequent terms, but thousands of terms tie
at the cutoff count and numpy's unstable sort decides which survive. Sort order for ties can differ
between CPUs (the feasibility run used a cloud x86 machine, this one is Apple arm64). Refit with
other tie-breaks and see how far the frontier numbers move.
"""

import time

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits

from tollgate import legacy as L
from tollgate.data import routerbench
from tollgate.data.splits import routerbench_split
from tollgate.results import Run

run = Run(__file__, seeds={"routerbench_split": 608, "random_tie_subsets": [1, 2]})
d = routerbench.load()
Q, C, ev = d.Q, d.C, d.eval_name
prompts = np.array([p[:4000] for p in d.prompt], dtype=object)
tr, te = routerbench_split(ev, seed=608)
Qte, Cte = Q[te], C[te]
lams = np.concatenate([[0.0], np.logspace(-1, 7, 240)])
c_best = Cte[:, 5].mean()
oh = OneHotEncoder(handle_unknown="ignore").fit(ev[tr].reshape(-1, 1))
lengths = np.array([len(p) for p in prompts], dtype=float)
ln = lambda ix: sparse.csr_matrix(np.log1p(lengths[ix]).reshape(-1, 1) / 10.0)  # noqa: E731


def features(vocabulary=None):
    kw = dict(ngram_range=(1, 2), sublinear_tf=True)
    tf = (TfidfVectorizer(vocabulary=vocabulary, **kw) if vocabulary is not None
          else TfidfVectorizer(max_features=60000, min_df=3, **kw))
    Xtr, Xte = tf.fit_transform(prompts[tr]), None
    Xte = tf.transform(prompts[te])
    X_tr = sparse.hstack([Xtr, oh.transform(ev[tr].reshape(-1, 1)), ln(tr)]).tocsr()
    X_te = sparse.hstack([Xte, oh.transform(ev[te].reshape(-1, 1)), ln(te)]).tocsr()
    return X_tr, X_te, tf


def frontier(X_tr, X_te, tol=1e-4, threads=None):
    with threadpool_limits(limits=threads):
        t0 = time.time()
        kw = dict(alpha=1.0, solver="sparse_cg", random_state=0, tol=tol)
        Qh = np.clip(Ridge(**kw).fit(X_tr, Q[tr]).predict(X_te), 0, 1)
        Ch = np.exp(Ridge(**kw).fit(X_tr, np.log(C[tr])).predict(X_te))
    hull = L.upper_envelope(L.sweep(Qh, Ch, Qte, Cte, lams))
    return Qh, {"max_q": float(hull[-1, 1]), "q_at_5pct": L.q_at_cost(hull, 0.05 * c_best),
                "q_at_25pct": L.q_at_cost(hull, 0.25 * c_best), "seconds": round(time.time() - t0, 1)}


# Part A
X_tr, X_te, tf_default = features()
part_a, preds = {}, {}
for name, (tol, threads) in {"tol 1e-4 (default), all threads": (1e-4, None), "tol 1e-4, 1 thread": (1e-4, 1),
                             "tol 1e-8, all threads": (1e-8, None)}.items():
    preds[name], part_a[name] = frontier(X_tr, X_te, tol, threads)
    print("A", name, part_a[name])
base = preds["tol 1e-4 (default), all threads"]
for name in part_a:
    part_a[name]["max_abs_pred_diff_vs_default"] = float(np.abs(preds[name] - base).max())

# Part B
cv = CountVectorizer(ngram_range=(1, 2), min_df=3).fit(prompts[tr])
terms = cv.get_feature_names_out()
counts = np.asarray(cv.transform(prompts[tr]).sum(axis=0)).ravel()
cut = np.sort(counts)[::-1][60000 - 1]
above = np.where(counts > cut)[0]
tied = np.where(counts == cut)[0]
slots = 60000 - len(above)
kept_here = set(tf_default.vocabulary_)
ties = {"vocabulary_after_min_df": len(terms), "cutoff_count": int(cut), "terms_above_cutoff": len(above),
        "terms_tied_at_cutoff": len(tied), "tied_slots": slots,
        "tied_terms_kept_on_this_machine": int(sum(terms[i] in kept_here for i in tied))}
print("B ties", ties)
variants = {"first tied terms alphabetically": tied[:slots], "last tied terms alphabetically": tied[-slots:]}
for s in (1, 2):
    variants[f"random tied subset, seed {s}"] = np.sort(np.random.default_rng(s).choice(tied, slots, replace=False))
part_b = {"sklearn order on this machine": part_a["tol 1e-4 (default), all threads"]}
for name, pick in variants.items():
    vocab = {t: k for k, t in enumerate(np.concatenate([terms[above], terms[pick]]))}
    Xb_tr, Xb_te, _ = features(vocab)
    _, part_b[name] = frontier(Xb_tr, Xb_te)
    print("B", name, part_b[name])
spread = {k: [min(v[k] for v in part_b.values()), max(v[k] for v in part_b.values())]
          for k in ("max_q", "q_at_5pct", "q_at_25pct")}

run.write("reproduction_ridge_sensitivity", {
    "question": "Why do ridge-based numbers differ slightly from the feasibility run?",
    "feasibility_values": {"max_q": 0.743821917808, "q_at_5pct": 0.6520325235969822, "q_at_25pct": 0.7278174967516657},
    "part_a_solver_tolerance_and_threads": part_a, "part_b_vocabulary_ties": ties,
    "part_b_frontier_by_tie_break": part_b, "part_b_range_across_tie_breaks": spread,
})
