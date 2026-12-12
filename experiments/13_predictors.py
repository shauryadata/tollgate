"""Step 5.1. Fit the RouterBench predictors on each split seed and cache their held-out predictions.

Predictors, all fitted on the training split only:
    task-mean        group mean of quality and cost by task type
    ridge text+task  ridge on TF-IDF text, log length and a one-hot task label
    ridge text       ridge on TF-IDF text and log length
Ridge penalties are chosen on a validation fold (20% of the training split, stratified by task type),
then the model is refitted on the whole training split. The same fold supplies the validation
predictions that the optimizer's-curse experiment uses to choose its fixes.
Writes results/predictors.json and data/cache/predictions_seed<seed>.npz (git-ignored).
"""

import time

import numpy as np

from tollgate.data import routerbench
from tollgate.data.splits import routerbench_split, validation_mask
from tollgate.paths import CACHE
from tollgate.predict.group_mean import GroupMean
from tollgate.predict.ridge import TextRidge, rmse
from tollgate.results import Run

SEEDS = (608, 609, 610, 611, 612)
run = Run(__file__, seeds={"routerbench_splits": SEEDS, "validation_fold": "same as the split seed"})
d = routerbench.load()
Q, C, ev, prompts = d.Q, d.C, d.eval_name, d.prompt
CACHE.mkdir(parents=True, exist_ok=True)
report = {}
for seed in SEEDS:
    t0 = time.time()
    tr, te = routerbench_split(ev, seed=seed)
    val = validation_mask(ev[tr], seed)
    inner = tr[~val]
    arrays = {"tr": tr, "te": te, "val": val}

    gm = GroupMean().fit(ev[tr], Q[tr], C[tr])
    gm_in = GroupMean().fit(ev[inner], Q[inner], C[inner])
    arrays.update(tm_Qh=gm.predict(ev[te])[0], tm_Ch=gm.predict(ev[te])[1], tm_se=gm.standard_error(ev[te]),
                  tm_n=gm.counts(ev[te]), tm_qglobal=gm.q_global,
                  tm_Qv=gm_in.predict(ev[tr][val])[0], tm_Cv=gm_in.predict(ev[tr][val])[1],
                  tm_se_v=gm_in.standard_error(ev[tr][val]), tm_n_v=gm_in.counts(ev[tr][val]),
                  tm_qglobal_v=gm_in.q_global)
    rec = {"task_mean": {"test_quality_rmse": rmse(arrays["tm_Qh"], Q[te]),
                         "test_log_cost_rmse": rmse(np.log(arrays["tm_Ch"]), np.log(C[te]))}}
    shared = {}
    for key, use_task in (("rt", True), ("ro", False)):
        m = TextRidge(use_task).fit(prompts[tr], ev[tr], Q[tr], C[tr], val, shared)
        Qh, Ch = m.predict(prompts[te], ev[te])
        arrays.update({f"{key}_Qh": Qh, f"{key}_Ch": Ch, f"{key}_sig": m.error_scale(ev[te]),
                       f"{key}_Qv": m.val_pred[0], f"{key}_Cv": m.val_pred[1],
                       f"{key}_sig_v": m.error_scale(ev[tr][val]),
                       f"{key}_ybar": Q[tr].mean(0), f"{key}_ybar_v": Q[inner].mean(0)})
        rec["ridge_text_task" if use_task else "ridge_text"] = {
            "alpha_quality": m.alpha_q, "alpha_log_cost": m.alpha_c, "validation": m.validation,
            "test_quality_rmse": rmse(Qh, Q[te]), "test_log_cost_rmse": rmse(np.log(Ch), np.log(C[te]))}
    np.savez_compressed(CACHE / f"predictions_seed{seed}.npz", **arrays)
    rec.update(train=len(tr), test=len(te), validation=int(val.sum()), seconds=round(time.time() - t0, 1))
    report[str(seed)] = rec
    print(seed, {k: (v.get("alpha_quality"), round(v["test_quality_rmse"], 4)) for k, v in rec.items()
                 if isinstance(v, dict)}, f"{rec['seconds']}s")

run.write("predictors", {
    "description": "Step 5.1: predictors fitted per split seed. Ridge alphas chosen on a validation fold "
                   "(20% of the training split) by RMSE, separately for quality and log cost. RMSE on the "
                   "held-out split. Predictions are cached in data/cache for the later experiments.",
    "alphas_tried": [0.3, 1.0, 3.0, 10.0, 30.0, 100.0], "seeds": report,
})
