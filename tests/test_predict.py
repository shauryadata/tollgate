"""Predictors and frontier helpers on small synthetic data (no datasets needed)."""

import numpy as np
import pytest

from tollgate.evaluate import frontier
from tollgate.predict.group_mean import GroupMean
from tollgate.predict.ridge import TextFeatures, TextRidge, vocabulary


def test_group_mean_predicts_training_means_and_global_for_unseen():
    keys = np.array(["a", "a", "b", "b", "b"])
    Q = np.array([[1, 0], [0, 0], [1, 1], [1, 0], [1, 1]], float)
    C = np.array([[1, 2], [3, 4], [5, 6], [7, 8], [9, 10]], float)
    gm = GroupMean().fit(keys, Q, C)
    q, c = gm.predict(np.array(["b", "a", "zzz"]))
    assert np.allclose(q[0], [1, 2 / 3]) and np.allclose(q[1], [0.5, 0])
    assert np.allclose(q[2], Q.mean(0)) and np.allclose(c[2], C.mean(0))
    assert np.allclose(c[1], [2, 3])
    assert np.allclose(gm.counts(np.array(["a", "zzz"])), [2, 0])


def test_group_mean_standard_error_and_shrinkage():
    rng = np.random.default_rng(0)
    keys = np.repeat(["big", "small"], [400, 4])
    Q = rng.random((404, 3))
    C = rng.random((404, 3)) + 0.1
    gm = GroupMean().fit(keys, Q, C)
    se = gm.standard_error(np.array(["big", "small"]))
    assert np.allclose(se[0], Q[:400].std(0, ddof=1) / 20)
    assert (se[1] > se[0]).all()
    q0, _ = gm.predict(np.array(["big", "small"]))
    q1, _ = gm.predict(np.array(["big", "small"]), shrink=10.0)
    moved = np.abs(q1 - q0)
    assert (moved[1] > moved[0]).all()
    assert np.allclose(q1[1], (4 * q0[1] + 10 * Q.mean(0)) / 14)
    assert np.allclose(gm.predict(np.array(["small"]), shrink=1e12)[0], Q.mean(0))


def test_vocabulary_breaks_count_ties_by_term():
    texts = ["zeta alpha", "zeta beta", "zeta gamma", "delta"]
    v = vocabulary(texts, max_features=2, min_df=1, ngram_range=(1, 1))
    assert v == ["alpha", "zeta"]
    assert vocabulary(texts[::-1], max_features=2, min_df=1, ngram_range=(1, 1)) == v


@pytest.fixture(scope="module")
def corpus():
    rng = np.random.default_rng(1)
    words = np.array(["add", "sum", "plus", "code", "loop", "def", "poem", "rhyme", "verse"])
    tasks = np.repeat(["math", "code", "poem"], 60)
    texts = [" ".join(rng.choice(words[3 * i:3 * i + 3], 6)) for i in np.repeat([0, 1, 2], 60)]
    Q = np.zeros((180, 2))
    Q[:60, 0], Q[60:120, 1], Q[120:, :] = 1.0, 1.0, 0.5
    C = np.tile([1e-4, 1e-3], (180, 1)) * (1 + rng.random((180, 2)))
    return np.array(texts, dtype=object), tasks, Q, C


def test_text_features_shapes(corpus):
    texts, tasks, _, _ = corpus
    f_task = TextFeatures(use_task=True).fit(texts, tasks)
    f_text = TextFeatures(use_task=False).fit(texts, tasks)
    n_vocab = len(f_task.tfidf.vocabulary_)
    assert f_task.transform(texts[:5], tasks[:5]).shape == (5, n_vocab + 3 + 1)
    assert f_text.transform(texts[:5], tasks[:5]).shape == (5, n_vocab + 1)


def test_text_ridge_learns_which_model_is_better(corpus):
    texts, tasks, Q, C = corpus
    val = np.zeros(len(texts), bool)
    val[::5] = True
    m = TextRidge(use_task=False, alphas=(0.1, 1.0, 10.0)).fit(texts, tasks, Q, C, val)
    assert m.alpha_q in (0.1, 1.0, 10.0) and len(m.validation["quality_rmse"]) == 3
    Qh, Ch = m.predict(texts, tasks)
    assert ((Qh >= 0) & (Qh <= 1)).all() and (Ch > 0).all()
    assert (Qh[:60, 0] > Qh[:60, 1]).mean() > 0.9 and (Qh[60:120, 1] > Qh[60:120, 0]).mean() > 0.9
    assert m.error_scale(np.array(["math", "unseen"])).shape == (2, 2)


def test_frontier_of_true_values_dominates_single_models():
    rng = np.random.default_rng(2)
    Q = (rng.random((500, 3)) < [0.5, 0.7, 0.8]).astype(float)
    C = np.tile([1.0, 3.0, 9.0], (500, 1)) * (1 + 0.1 * rng.random((500, 3)))
    pts = frontier.points(frontier.assignments(Q, C, ref=2), Q, C)
    hull = frontier.upper_envelope(pts)
    single = np.c_[C.mean(0), Q.mean(0)]
    for c, q in single:
        # a single model's mean cost can sit one ulp left of the same plan's point on the hull
        assert frontier.q_at_cost(hull, c * (1 + 1e-12)) >= q - 1e-12
    s = frontier.summary(hull, single, ref=2, fractions=(0.5, 1.0))
    assert s["saving_at_reference_quality_pct"] > 0 and s["gain_over_single_mix_at_50pct"] >= 0
