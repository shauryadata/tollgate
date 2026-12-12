"""Why are the Step 5 ridge frontiers better than the Step 2 ones?

Step 2 fixed the penalty at alpha = 1 and used scikit-learn's vocabulary. Step 5 uses a deterministic
vocabulary and picks alpha on a validation fold (10 for quality and 1 for log cost, on every seed).
Refitting with alpha = 1 and the deterministic vocabulary on split seed 608 separates the two changes.
Writes results/ridge_penalty_check.json.
"""

import numpy as np

from tollgate import results
from tollgate.data import routerbench
from tollgate.data.splits import routerbench_split, validation_mask
from tollgate.evaluate import frontier
from tollgate.predict.ridge import TextRidge
from tollgate.results import Run

KEYS = ("max_quality", "quality_at_5pct", "quality_at_10pct", "quality_at_25pct", "saving_at_reference_quality_pct")
run = Run(__file__, seeds={"routerbench_split": 608})
d = routerbench.load()
tr, te = routerbench_split(d.eval_name, seed=608)
val = validation_mask(d.eval_name[tr], 608)
Qte, Cte = d.Q[te], d.C[te]
single = np.c_[Cte.mean(0), Qte.mean(0)]
step2 = results.read("reproduction")["routerbench_summary"]
step5 = results.read("frontier_routerbench")["primary"]
shared, out = {}, {}
for label, use_task, key2 in (("ridge text+task", True, "ridge_text_task"), ("ridge text", False, "ridge_text_only")):
    m = TextRidge(use_task, alphas=(1.0,)).fit(d.prompt[tr], d.eval_name[tr], d.Q[tr], d.C[tr], val, shared)
    Qh, Ch = m.predict(d.prompt[te], d.eval_name[te])
    hull = frontier.upper_envelope(frontier.points(frontier.assignments(Qh, Ch, d.reference), Qte, Cte))
    s = frontier.summary(hull, single, d.reference)
    s2 = {"max_quality": step2[key2]["max_q"], "quality_at_5pct": step2[key2]["q_at_5pct_budget"],
          "quality_at_10pct": step2[key2]["q_at_10pct_budget"], "quality_at_25pct": step2[key2]["q_at_25pct_budget"],
          "saving_at_reference_quality_pct": step2[key2]["saving_vs_best_single_pct"]}
    out[label] = {k: {"step2_alpha1_sklearn_vocabulary": s2[k], "alpha1_deterministic_vocabulary": s[k],
                      "step5_alpha_chosen": step5[label][k]} for k in KEYS}
    print(label, {k: [None if v is None else round(v, 4) for v in out[label][k].values()] for k in KEYS})
run.write("ridge_penalty_check", {
    "description": "Ridge frontier numbers on split seed 608 under three settings: Step 2 (alpha 1, scikit-learn "
                   "vocabulary), alpha 1 with the deterministic vocabulary, and Step 5 (alpha chosen on the "
                   "validation fold). If the middle column matches Step 2, the gain comes from the penalty.",
    "results": out,
})
