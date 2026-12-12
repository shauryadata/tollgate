"""Train and test splits. Same logic and seeds as the feasibility run."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ROUTERBENCH_SEED = 608
BANK_SEEDS = range(60)


def routerbench_split(eval_name: np.ndarray, seed: int = ROUTERBENCH_SEED, test_size: float = 0.30,
                      rare_threshold: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Stratified by task type. Types with fewer than 5 rows are pooled, for stratification only."""
    idx = np.arange(len(eval_name))
    counts = pd.Series(eval_name).value_counts()
    strat = np.where(pd.Series(eval_name).map(counts).to_numpy() < rare_threshold, "_rare", eval_name)
    tr, te = train_test_split(idx, test_size=test_size, random_state=seed, stratify=strat)
    return tr, te


def bank_split(family: np.ndarray, seed: int, fit_frac: float = 0.30) -> np.ndarray:
    """Boolean mask of fitting tasks: 30% of each family, families in sorted order."""
    g = np.random.default_rng(seed)
    fit = np.zeros(len(family), bool)
    for f in np.unique(family):
        ix = np.where(family == f)[0]
        fit[g.choice(ix, size=max(1, int(fit_frac * len(ix))), replace=False)] = True
    return fit
