"""Ridge regression on TF-IDF text features: regularized least squares,

    minimize ||X w - y||^2 + alpha ||w||^2,

fitted separately for quality (one output per model, clipped to [0, 1]) and for log cost (one output per
model, exponentiated). Features: TF-IDF of word unigrams and bigrams of the first 4,000 characters,
log prompt length, and, in one variant, a one-hot task label.

The penalty alpha is explicit and is chosen from a grid on a validation fold inside the training split:
fit on the rest of the training split, keep the alpha with the lowest validation RMSE, refit on the
whole training split. Quality and log cost get their own alpha.

The vocabulary is deterministic. TfidfVectorizer(max_features=...) ranks terms by corpus count and
breaks ties with an unstable sort whose order differs between machines; on RouterBench 9,311 terms
tie for the last 5,195 places (results/reproduction_ridge_sensitivity.json). Here ties are broken by
the term itself.
"""

from __future__ import annotations

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.preprocessing import OneHotEncoder

ALPHAS = (0.3, 1.0, 3.0, 10.0, 30.0, 100.0)
MAX_CHARS, MAX_FEATURES, MIN_DF, NGRAMS = 4000, 60000, 3, (1, 2)


def vocabulary(texts, max_features: int = MAX_FEATURES, min_df: int = MIN_DF, ngram_range=NGRAMS) -> list[str]:
    """The max_features most frequent terms (corpus count), ties broken alphabetically."""
    cv = CountVectorizer(ngram_range=ngram_range, min_df=min_df)
    counts = np.asarray(cv.fit_transform(texts).sum(0)).ravel()
    terms = cv.get_feature_names_out()
    keep = np.lexsort((terms, -counts))[:max_features]
    return sorted(terms[keep].tolist())


class TextFeatures:
    """TF-IDF on a fixed deterministic vocabulary, log length, and optionally a one-hot task label."""

    def __init__(self, use_task: bool):
        self.use_task = use_task

    def fit(self, texts, tasks) -> TextFeatures:
        texts = [t[:MAX_CHARS] for t in texts]
        self.tfidf = TfidfVectorizer(vocabulary=vocabulary(texts), ngram_range=NGRAMS, sublinear_tf=True).fit(texts)
        self.onehot = OneHotEncoder(handle_unknown="ignore").fit(np.asarray(tasks).reshape(-1, 1))
        return self

    def transform(self, texts, tasks, text_matrix=None) -> sparse.csr_matrix:
        if text_matrix is None:
            text_matrix = self.tfidf.transform([t[:MAX_CHARS] for t in texts])
        length = np.log1p(np.array([min(len(t), MAX_CHARS) for t in texts], float)) / 10.0
        blocks = [text_matrix, sparse.csr_matrix(length.reshape(-1, 1))]
        if self.use_task:
            blocks.insert(1, self.onehot.transform(np.asarray(tasks).reshape(-1, 1)))
        return sparse.hstack(blocks).tocsr()


def fit_ridge(X, Y, alpha: float) -> Ridge:
    return Ridge(alpha=alpha, solver="sparse_cg", random_state=0).fit(X, Y)


def rmse(A: np.ndarray, B: np.ndarray) -> float:
    return float(np.sqrt(((A - B) ** 2).mean()))


class TextRidge:
    """Quality and log-cost ridge models with alpha chosen on a validation fold."""

    def __init__(self, use_task: bool, alphas=ALPHAS):
        self.use_task, self.alphas = use_task, tuple(alphas)

    def fit(self, texts, tasks, Q, C, val: np.ndarray, shared: dict | None = None) -> TextRidge:
        """val: boolean mask over the training rows. `shared` caches text matrices between the two variants."""
        texts, tasks = np.asarray(texts, dtype=object), np.asarray(tasks)
        fit = ~val
        shared = {} if shared is None else shared
        if "inner" not in shared:
            f_in = TextFeatures(use_task=True).fit(texts[fit], tasks[fit])
            shared["inner"] = (f_in, f_in.tfidf.transform([t[:MAX_CHARS] for t in texts[fit]]),
                               f_in.tfidf.transform([t[:MAX_CHARS] for t in texts[val]]))
        f_in, T_fit, T_val = shared["inner"]
        f_in = _variant(f_in, self.use_task)
        X_fit = f_in.transform(texts[fit], tasks[fit], T_fit)
        X_val = f_in.transform(texts[val], tasks[val], T_val)
        logC = np.log(C)
        self.validation = {"alphas": self.alphas, "quality_rmse": [], "log_cost_rmse": []}
        preds_q, preds_c = {}, {}
        for a in self.alphas:
            preds_q[a] = np.clip(fit_ridge(X_fit, Q[fit], a).predict(X_val), 0, 1)
            preds_c[a] = fit_ridge(X_fit, logC[fit], a).predict(X_val)
            self.validation["quality_rmse"].append(rmse(preds_q[a], Q[val]))
            self.validation["log_cost_rmse"].append(rmse(preds_c[a], logC[val]))
        self.alpha_q = self.alphas[int(np.argmin(self.validation["quality_rmse"]))]
        self.alpha_c = self.alphas[int(np.argmin(self.validation["log_cost_rmse"]))]
        self.val_pred = (preds_q[self.alpha_q], np.exp(preds_c[self.alpha_c]))
        resid = preds_q[self.alpha_q] - Q[val]
        self.residual_rmse = _rmse_by_group(resid, tasks[val])
        self.residual_rmse_global = np.sqrt((resid**2).mean(0))
        if "full" not in shared:
            f_all = TextFeatures(use_task=True).fit(texts, tasks)
            shared["full"] = (f_all, f_all.tfidf.transform([t[:MAX_CHARS] for t in texts]))
        f_all, T_all = shared["full"]
        self.features = _variant(f_all, self.use_task)
        X = self.features.transform(texts, tasks, T_all)
        self.model_q, self.model_c = fit_ridge(X, Q, self.alpha_q), fit_ridge(X, logC, self.alpha_c)
        return self

    def predict(self, texts, tasks, text_matrix=None) -> tuple[np.ndarray, np.ndarray]:
        X = self.features.transform(list(texts), tasks, text_matrix)
        return np.clip(self.model_q.predict(X), 0, 1), np.exp(self.model_c.predict(X))

    def error_scale(self, tasks) -> np.ndarray:
        """Validation RMSE of each model's quality prediction on the query's task type (global if unseen)."""
        return np.vstack([self.residual_rmse.get(t, self.residual_rmse_global) for t in np.asarray(tasks)])


def _variant(f: TextFeatures, use_task: bool) -> TextFeatures:
    g = TextFeatures(use_task)
    g.tfidf, g.onehot = f.tfidf, f.onehot
    return g


def _rmse_by_group(resid: np.ndarray, groups: np.ndarray) -> dict:
    out = {}
    for g in np.unique(groups):
        out[g] = np.sqrt((resid[groups == g] ** 2).mean(0))
    return out
