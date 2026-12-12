"""Group-mean router: predict a query's quality and cost on each model by the training mean of its group
(task type for RouterBench, family or category for the response bank).

Also gives what the optimizer's-curse fixes need:
    standard_error   s_gj / sqrt(n_g), the standard error of group g's mean quality on model j
    shrink=k         (n_g * mean_g + k * global mean) / (n_g + k), a pseudo-count pull toward the global
                     mean that moves small groups the most
A group never seen in training gets the global mean, and as its standard error the spread of single
outcomes, since nothing is known about that group's mean.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


class GroupMean:
    def fit(self, keys: np.ndarray, Q: np.ndarray, C: np.ndarray) -> GroupMean:
        keys = np.asarray(keys).astype(str)
        gq = pd.DataFrame(Q).groupby(keys)
        self.groups = pd.Index(gq.size().index.to_numpy())
        self.q = gq.mean().to_numpy(copy=True)
        self.s = gq.std(ddof=1).fillna(0.0).to_numpy(copy=True)
        self.n = gq.size().to_numpy(copy=True).astype(float)
        self.c = pd.DataFrame(C).groupby(keys).mean().to_numpy(copy=True)
        self.q_global, self.c_global = Q.mean(0), C.mean(0)
        self.s_global = Q.std(0, ddof=1)
        return self

    def _locate(self, keys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        pos = self.groups.get_indexer(np.asarray(keys).astype(str))
        return pos, pos >= 0

    def counts(self, keys: np.ndarray) -> np.ndarray:
        pos, seen = self._locate(keys)
        return np.where(seen, self.n[pos], 0.0)

    def predict(self, keys: np.ndarray, shrink: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
        pos, seen = self._locate(keys)
        q = np.where(seen[:, None], self.q[pos], self.q_global)
        if shrink > 0:
            n = self.counts(keys)[:, None]
            q = (n * q + shrink * self.q_global) / (n + shrink)
        c = np.where(seen[:, None], self.c[pos], self.c_global)
        return q, c

    def standard_error(self, keys: np.ndarray) -> np.ndarray:
        pos, seen = self._locate(keys)
        n = np.maximum(self.counts(keys), 1.0)[:, None]
        return np.where(seen[:, None], self.s[pos] / np.sqrt(n), self.s_global)
