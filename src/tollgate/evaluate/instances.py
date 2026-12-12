"""Problem instances built from the held-out RouterBench queries, the same way as the feasibility run.

Two kinds of instance:
    oracle     true quality and cost of every query (the hindsight problem)
    task-mean  quality and cost predicted by the training-split mean of the query's task type, which
               makes every query of a task type identical, so the dual rule sees large blocks of ties
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from tollgate.data import routerbench
from tollgate.data.splits import routerbench_split
from tollgate.optim.problem import RoutingProblem

SUBSAMPLE_SEED = 608
REFERENCE = routerbench.MODELS.index(routerbench.REFERENCE)
KINDS = ("oracle", "task-mean")


@lru_cache(maxsize=2)
def routerbench_test(seed: int = 608) -> dict:
    """True Q and C on the held-out split, task-mean predictions for it, model short names, task types."""
    d = routerbench.load()
    tr, te = routerbench_split(d.eval_name, seed=seed)
    gq = pd.DataFrame(d.Q[tr]).groupby(d.eval_name[tr]).mean()
    gc = pd.DataFrame(d.C[tr]).groupby(d.eval_name[tr]).mean()
    Qh = gq.reindex(d.eval_name[te]).to_numpy(copy=True)
    Ch = gc.reindex(d.eval_name[te]).to_numpy(copy=True)
    missing = np.isnan(Qh).any(1)
    Qh[missing], Ch[missing] = d.Q[tr].mean(0), d.C[tr].mean(0)
    return {"Q": d.Q[te], "C": d.C[te], "Qh": Qh, "Ch": Ch, "names": tuple(d.short), "task": d.eval_name[te]}


def subsample_index(n: int, n_test: int, seed: int = SUBSAMPLE_SEED) -> np.ndarray:
    """Same draw as feas_rb_lp.py for n = 3,000. Uses all test queries when n reaches the test size."""
    if n >= n_test:
        return np.arange(n_test)
    return np.random.default_rng(seed).choice(n_test, size=n, replace=False)


def matrices(n: int, kind: str = "oracle", seed: int = SUBSAMPLE_SEED) -> tuple[np.ndarray, np.ndarray]:
    t = routerbench_test()
    sub = subsample_index(n, len(t["Q"]), seed)
    if kind == "oracle":
        return t["Q"][sub], t["C"][sub]
    if kind == "task-mean":
        return t["Qh"][sub], t["Ch"][sub]
    raise ValueError(f"unknown instance kind {kind!r}")


def problem(n: int, fraction: float, kind: str = "oracle", caps=None, seed: int = SUBSAMPLE_SEED) -> RoutingProblem:
    """Problem on n held-out queries. The budget is a fraction of GPT-4's mean cost on those queries."""
    Q, C = matrices(n, kind, seed)
    return RoutingProblem.from_fraction(Q, C, fraction, reference=REFERENCE, caps=caps,
                                        names=routerbench_test()["names"])
