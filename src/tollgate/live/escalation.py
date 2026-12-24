"""Gate 2C, part C: can the cheap call say when to escalate?

Every task goes to a probe first, and the probe is always paid. From what comes back the policy keeps the answer or
pays one stronger arm as well. docs/live/ANALYSIS-PLAN-2C.md fixes the signals, the predictors, the controls, and the
number.

A policy is two predictions per task and option: how likely the option's answer is right, and what the option adds to
the bill. Gate 1's dual rule turns them into a plan at every price, and `routing.summarize` scores the plans as it
scores the category router's, against the same budget: a share of what opus-xhigh costs when it is asked directly.
Nothing here reads a grade of the task that is being routed.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import beta
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score

from tollgate.data.splits import BANK_FIT_FRACTION
from tollgate.evaluate import frontier
from tollgate.live import analysis as A
from tollgate.live import routing as R
from tollgate.live.effort import FRACTIONS
from tollgate.live.grading import CUT_OFF
from tollgate.live.routing import WORKLOADS, Table
from tollgate.optim import dual
from tollgate.predict.group_mean import GroupMean

PROBE, SECOND_PROBE = "haiku-med", "haiku-high"
# What the probe's answer shows without a grade. The first three are counts and enter as log(1 + count). The last
# three exist for coding tasks only and are 0 elsewhere: the task's public tests, run on the probe's code.
SIGNALS = ("thinking_tokens", "output_tokens", "input_tokens", "thought", "cut_off", "parsed",
           "public_all", "public_share", "public_timeout")
PRIMARY = "logistic"
SECONDARY = ("boosted", "levels", "two_probes")
CONTROLS = ("category_probe", "shuffled", "random")
SHARES = (0.10, 0.50, 0.70)  # of the tasks fitted, next to the 30% of the protocol
BINS = 10  # of the reliability table
ERROR, CONFIDENCE, SIZES = 0.05, 0.95, 10  # of the guarantee
TENTHS = 10


def signals(answers: pd.DataFrame, public: pd.DataFrame, tasks: np.ndarray, arm: str = PROBE,
            sample: int = 0) -> np.ndarray:
    """One line per task, in the order of `tasks`: the columns of SIGNALS for this arm's answer.

    A refused answer comes without a count of thinking tokens. It counts as none.
    """
    rows = answers[(answers["arm"] == arm) & (answers["sample_index"] == sample)].set_index("task_id").loc[tasks]
    tokens = np.nan_to_num(rows[["thinking_tokens", "output_tokens", "input_tokens"]].to_numpy(float), nan=0.0)
    counts = np.log1p(tokens)
    flags = np.c_[tokens[:, 0] > 0, rows["stop_reason"].isin(CUT_OFF).to_numpy(),
                  rows["parse_ok"].to_numpy().astype(bool)].astype(float)
    mine = public[(public["arm"] == arm) & (public["sample_index"] == sample)].set_index("task_id")
    missing = set(rows.index[rows["family"].to_numpy() == "livecodebench"]) - set(mine.index)
    if missing:
        raise ValueError(f"{len(missing)} coding answers of {arm} have no public-test row, e.g. {sorted(missing)[0]}")
    tests = mine.reindex(tasks)[["all_passed", "share_passed", "timed_out"]].astype(float).fillna(0.0).to_numpy()
    return np.c_[counts, flags, tests]


def agreement(answers: pd.DataFrame, public: pd.DataFrame, tasks: np.ndarray,
              arms: tuple[tuple[str, int], tuple[str, int]] = ((PROBE, 0), (SECOND_PROBE, 0))) -> np.ndarray:
    """Whether two answers to a task say the same, as far as that shows without a grade.

    Multiple choice: both gave a letter and it is the same one. Coding: both pass the same number of public tests.
    """
    sides = []
    for arm, sample in arms:
        rows = answers[(answers["arm"] == arm) & (answers["sample_index"] == sample)].set_index("task_id").loc[tasks]
        mine = public[(public["arm"] == arm) & (public["sample_index"] == sample)].set_index("task_id")
        sides.append((rows, mine.reindex(tasks)["tests_passed"].fillna(-1).to_numpy()))
    (a, tests_a), (b, tests_b) = sides
    letters = (a["parse_ok"].to_numpy().astype(bool) & b["parse_ok"].to_numpy().astype(bool)
               & (a["parsed_answer"].to_numpy() == b["parsed_answer"].to_numpy()))
    return np.where(a["family"].to_numpy() == "livecodebench", tests_a == tests_b, letters).astype(float)


# Predictors. Each learns on the fitted tasks of one family and guesses quality and cost of every option.


@dataclass(frozen=True)
class Design:
    """Signals scaled with the fitted tasks' mean and spread, and one column per category seen there."""

    mean: np.ndarray
    sd: np.ndarray
    used: np.ndarray  # a signal that does not vary among the fitted tasks says nothing and is left out
    levels: np.ndarray

    @classmethod
    def fit(cls, S: np.ndarray, category: np.ndarray) -> Design:
        sd = S.std(0)
        used = sd > 1e-12
        return cls(S[:, used].mean(0), sd[used], used, np.unique(category))

    def __call__(self, S: np.ndarray, category: np.ndarray) -> np.ndarray:
        return np.c_[(S[:, self.used] - self.mean) / self.sd, (category[:, None] == self.levels).astype(float)]


def fit_right(X: np.ndarray, y: np.ndarray):
    """A logistic regression for "this answer is right". With one outcome only there is nothing to fit."""
    if y.min() == y.max():
        return float(y[0])
    return LogisticRegression(C=1.0, max_iter=2000).fit(X, y)


def guess_right(model, X: np.ndarray) -> np.ndarray:
    return np.full(len(X), model) if isinstance(model, float) else model.predict_proba(X)[:, 1]


def fit_cost(X: np.ndarray, cost: np.ndarray):
    """The mean cost of an arm on a task: a ridge regression of the log cost, brought back to dollars.

    The mean of exp(error) on the fitted tasks is the factor that makes the guesses right on average there.
    """
    y = np.log(np.maximum(cost, 1e-12))
    model = Ridge(alpha=1.0).fit(X, y)
    return model, float(np.exp(y - model.predict(X)).mean())


def guess_cost(model, X: np.ndarray) -> np.ndarray:
    return np.exp(model[0].predict(X)) * model[1]


class PerFamily:
    """Fit and guess one family at a time. A signal such as thinking length means something else in each."""

    def fit(self, S: np.ndarray, family: np.ndarray, category: np.ndarray, Q: np.ndarray, C: np.ndarray):
        self.options = Q.shape[1]
        self.states = {f: self.learn(S[r], category[r], Q[r], C[r])
                       for f in np.unique(family) for r in [family == f]}
        return self

    def predict(self, S: np.ndarray, family: np.ndarray, category: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        Qh, Ch = np.empty((len(S), self.options)), np.empty((len(S), self.options))
        for f in np.unique(family):
            r = family == f
            Qh[r], Ch[r] = self.guess(self.states[f], S[r], category[r])
        return Qh, Ch


class Logistic(PerFamily):
    """The primary predictor: per option a logistic regression for quality and a ridge regression for log cost."""

    def learn(self, S, category, Q, C):
        design = Design.fit(S, category)
        X = design(S, category)
        return design, [fit_right(X, Q[:, j]) for j in range(Q.shape[1])], [fit_cost(X, C[:, j]) for j in range(
            C.shape[1])]

    def guess(self, state, S, category):
        design, right, cost = state
        X = design(S, category)
        return np.c_[*[guess_right(m, X) for m in right]], np.c_[*[guess_cost(m, X) for m in cost]]


class Boosted(PerFamily):
    """Gradient boosting on the same inputs. Small trees and few of them, because a family has few fitted tasks."""

    SETTINGS = {"max_iter": 100, "learning_rate": 0.05, "max_leaf_nodes": 8, "min_samples_leaf": 20,
                "l2_regularization": 1.0, "early_stopping": False, "random_state": 0}

    @staticmethod
    def inputs(S, category, levels):
        place = np.searchsorted(levels, category)
        known = (place < len(levels)) & (levels[np.minimum(place, len(levels) - 1)] == category)
        return np.c_[S, np.where(known, place, np.nan)]  # a category that was never fitted is a missing value

    def learn(self, S, category, Q, C):
        levels = np.unique(category)
        X, last = self.inputs(S, category, levels), [S.shape[1]]
        right = [float(Q[0, j]) if Q[:, j].min() == Q[:, j].max() else HistGradientBoostingClassifier(
            categorical_features=last, **self.SETTINGS).fit(X, Q[:, j]) for j in range(Q.shape[1])]
        cost = []
        for j in range(C.shape[1]):
            y = np.log(np.maximum(C[:, j], 1e-12))
            model = HistGradientBoostingRegressor(categorical_features=last, **self.SETTINGS).fit(X, y)
            cost.append((model, float(np.exp(y - model.predict(X)).mean())))
        return levels, right, cost

    def guess(self, state, S, category):
        levels, right, cost = state
        X = self.inputs(S, category, levels)
        return np.c_[*[guess_right(m, X) for m in right]], np.c_[*[guess_cost(m, X) for m in cost]]


class Levels(PerFamily):
    """A table of means by category and three levels of the probe's thinking length, pulled toward the category's
    mean. The cut points are the thirds of the fitted tasks."""

    PULL = 10.0  # a cell counts as its own tasks plus this many tasks at the category's mean

    @staticmethod
    def keys(S, category, cuts):
        return np.char.add(np.char.add(category.astype(str), "|"), np.searchsorted(cuts, S[:, 0]).astype(str))

    def learn(self, S, category, Q, C):
        cuts = np.quantile(S[:, 0], [1 / 3, 2 / 3])
        return cuts, GroupMean().fit(self.keys(S, category, cuts), Q, C), GroupMean().fit(category, Q, C)

    def guess(self, state, S, category):
        cuts, fine, coarse = state
        keys = self.keys(S, category, cuts)
        (q, c), (q0, c0), n = fine.predict(keys), coarse.predict(category), fine.counts(keys)[:, None]
        return (n * q + self.PULL * q0) / (n + self.PULL), (n * c + self.PULL * c0) / (n + self.PULL)


class Category:
    """The category router's predictions, in the same form. It does not look at the signals."""

    def fit(self, S, family, category, Q, C):
        self.means = GroupMean().fit(category, Q, C)
        return self

    def predict(self, S, family, category):
        return self.means.predict(category)


PREDICTORS = {"logistic": Logistic, "boosted": Boosted, "levels": Levels}


# The policy's bill, its plans, and the control with tasks picked at random


def added(Ch: np.ndarray, probes: tuple[int, ...]) -> np.ndarray:
    """What each option adds to the bill once the probes are paid. Keeping a probe's answer adds nothing."""
    out = Ch.copy()
    out[:, list(probes)] = 0.0
    return out


def total(t: Table, probes: tuple[int, ...]) -> np.ndarray:
    """What each option costs in all: the probes on every task, and a stronger arm on top of them."""
    paid = t.C[:, list(probes)].sum(1, keepdims=True)
    out = t.C + paid
    out[:, list(probes)] = paid
    return out


def plans(Qh: np.ndarray, Ch: np.ndarray, score: Table, probes: tuple[int, ...],
          workload: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sweep the price on these predictions and score every plan with the probes paid on every task.

    Returns the plans as (mean cost, mean quality), the option each plan gives each task, and every arm asked directly
    as (mean cost, mean quality). The last is what the budgets and the best mix are measured with.
    """
    w = R.weights(score.family, workload)[:, None]
    chosen = frontier.assignments(Qh * w, added(Ch, probes) * w, score.ref)
    single = np.c_[(score.C * w).mean(0), (score.Q * w).mean(0)]
    return frontier.points(chosen, score.Q * w, total(score, probes) * w), chosen, single


def random_points(chosen: np.ndarray, score: Table, probes: tuple[int, ...], workload: str) -> np.ndarray:
    """The same plans with the tasks picked at random: in each family every option gets the share of the tasks that
    the plan gives it, but not the tasks. In expectation, so nothing is drawn."""
    w = R.weights(score.family, workload)
    Q, C, n = score.Q * w[:, None], total(score, probes) * w[:, None], len(w)
    out = np.zeros((len(chosen), 2))
    for f in np.unique(score.family):
        r = score.family == f
        share = np.stack([((chosen[:, r] == j) * w[r]).sum(1) for j in range(Q.shape[1])], axis=1) / w[r].sum()
        out += np.c_[share @ C[r].sum(0), share @ Q[r].sum(0)] / n
    return out


def fixed_price(fitted: tuple, a: Table, held: tuple, b: Table, probes: tuple[int, ...], workload: str) -> list:
    """Set the price on the fitted tasks so that their plan meets the budget, then use that price on the others.

    This is the rule as it would run: one price, known before a task arrives. Returns what it delivers at each budget
    and what it spends, as a share of the reference's cost. None where no price fits the budget.
    """
    wa, wb = R.weights(a.family, workload)[:, None], R.weights(b.family, workload)[:, None]
    Qa, Ca, Qb, Cb = fitted[0] * wa, added(fitted[1], probes) * wa, held[0] * wb, added(held[1], probes) * wb
    cost = frontier.points(frontier.assignments(Qa, Ca, a.ref), a.Q * wa, total(a, probes) * wa)[:, 0]
    rows, paid, out = np.arange(len(Qb)), total(b, probes) * wb, []
    for fraction in FRACTIONS:
        within = np.flatnonzero(cost <= fraction * float((a.C[:, a.ref] * wa[:, 0]).mean()))
        if not len(within):
            out.append(None)
            continue
        # `frontier.assignments` prices the cost in units of the reference's mean. This is the same price in dollars.
        chosen = dual.assign(Qb, Cb, frontier.PRICES[within[0]] / Ca[:, a.ref].mean())
        out.append({"quality": float((b.Q * wb)[rows, chosen].mean()),
                    "cost_share": float(paid[rows, chosen].mean() / (b.C[:, b.ref] * wb[:, 0]).mean())})
    return out


# How good the predictions are, and the set of answers that can be kept with a guarantee


def prediction_quality(guess: tuple, score: Table, probes: tuple[int, ...]) -> dict:
    """Per family and option, on tasks that were not fitted: AUC and Brier score of "this answer is right", and how
    far the guessed cost is from the cost. Also the counts of the reliability table for the first probe."""
    Qh, Ch = guess
    out, edges = {}, np.linspace(0, 1, BINS + 1)
    for f in np.unique(score.family):
        r = score.family == f
        rows = []
        for j, name in enumerate(score.names):
            y, p, c, ch = score.Q[r, j], Qh[r, j], score.C[r, j], Ch[r, j]
            rows.append({"option": name, "auc": float(roc_auc_score(y, p)) if y.min() != y.max() else None,
                         "brier": float(((p - y) ** 2).mean()), "right": float(y.mean()),
                         "cost_error": float(np.abs(ch - c).mean() / c.mean()),
                         "cost_bias": float(ch.mean() / c.mean() - 1)})
        y, p = score.Q[r, probes[0]], Qh[r, probes[0]]
        place = np.minimum(np.searchsorted(edges, p, side="right") - 1, BINS - 1)
        out[f] = {"options": rows, "reliability": np.stack([np.bincount(place, weights=x, minlength=BINS) for x in (
            np.ones(len(p)), p, y)])}
    return out


def upper_bound(wrong: int, kept: int, confidence: float) -> float:
    """The exact binomial bound of Clopper and Pearson: the largest error rate that would still give so few wrong
    answers among so many with a chance above 1 - confidence."""
    return 1.0 if wrong >= kept else float(beta.ppf(confidence, wrong + 1, kept - wrong))


def guarantee(Sa: np.ndarray, a: Table, Sb: np.ndarray, b: Table, probe: int, rng: np.random.Generator) -> dict:
    """Which answers of the probe can be kept with at most 5% of them wrong, at 95% confidence?

    Half of the fitted tasks of a family fit the model for "the probe is right". On the other half the kept set is
    chosen: the tasks whose guess is at least a threshold. Ten sizes are tried, a tenth to all of that half. Each is
    tested at a tenth of the 5% that may go wrong, so that the choice among them is covered too. The largest size
    that passes is taken. If none passes, nothing is kept. Reports what happens on the tasks that were never fitted.
    """
    out = {}
    for f in np.unique(a.family):
        mine = rng.permutation(np.flatnonzero(a.family == f))
        learn, check = mine[:len(mine) // 2], mine[len(mine) // 2:]
        design = Design.fit(Sa[learn], a.category[learn])
        model = fit_right(design(Sa[learn], a.category[learn]), a.Q[learn, probe])
        p, y = guess_right(model, design(Sa[check], a.category[check])), a.Q[check, probe]
        threshold, level = None, 1 - (1 - CONFIDENCE) / SIZES
        for size in range(1, SIZES + 1):
            cut = np.sort(p)[::-1][int(np.ceil(size / SIZES * len(p))) - 1]
            kept = p >= cut
            if upper_bound(int(kept.sum() - y[kept].sum()), int(kept.sum()), level) <= ERROR:
                threshold = float(cut)
        r = b.family == f
        row = {"threshold": threshold, "checked_on": len(check), "tasks": int(r.sum()), "kept": 0.0,
               "wrong_among_kept": None, "held": True}
        if threshold is not None:
            kept = guess_right(model, design(Sb[r], b.category[r])) >= threshold
            wrong = 1 - b.Q[r, probe][kept]
            row |= {"kept": float(kept.mean()), "wrong_among_kept": float(wrong.mean()) if kept.any() else None,
                    "held": bool(not kept.any() or wrong.mean() <= ERROR)}
        out[f] = row
    return out


# One split


@dataclass(frozen=True)
class Second:
    """The tasks that were answered twice: which rows of the table they are, their second answers, and the signals
    of the probe's second answer."""

    has: np.ndarray
    table: Table
    S: np.ndarray


@dataclass(frozen=True)
class Setup:
    """What a worker needs to score one split of one menu."""

    table: Table  # every arm of the menu, asked directly
    S: np.ndarray  # the probe's signals
    masks: np.ndarray  # which tasks are fitted, one line per split
    seeds: tuple[int, ...]
    S2: np.ndarray | None = None  # the second probe's signals and, last, whether the two agree
    second: Second | None = None
    full: bool = True  # also the secondary predictors, the controls, and the checks

    def probes(self, two: bool = False) -> tuple[int, ...]:
        return tuple(self.table.names.index(n) for n in ((PROBE, SECOND_PROBE) if two else (PROBE,)))


def primary(a: Table, Sa: np.ndarray, b: Table, Sb: np.ndarray, probes: tuple[int, ...]) -> np.ndarray:
    """(workloads, [escalation router, category router, best mix], budgets) for one fit. The number of part C is the
    first minus the second. The bootstrap calls this ten thousand times, so it computes nothing else."""
    Qh, Ch = Logistic().fit(Sa, a.family, a.category, a.Q, a.C).predict(Sb, b.family, b.category)
    out = []
    for workload in WORKLOADS:
        keep = R.of_workload(b.family, workload)
        rows = b.rows(keep)
        points, _, single = plans(Qh[keep], Ch[keep], rows, probes, workload)
        mine = R.summarize(points, single, rows.ref, fractions=FRACTIONS)
        direct = R.score_policy("category", a.rows(R.of_workload(a.family, workload)), rows, workload,
                                fractions=FRACTIONS)
        out.append([mine["router"], direct["router"], mine["mix"]])
    return np.array(out, float)


def shuffled(S: np.ndarray, family: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Every task gets the signals of another task of its family. The category stays where it is."""
    out = S.copy()
    for f in np.unique(family):
        mine = np.flatnonzero(family == f)
        out[mine] = S[rng.permutation(mine)]
    return out


def score_split(setup: Setup, k: int) -> dict:
    """Every policy and control on one split, in every workload, and the checks of the primary predictor."""
    t, fit = setup.table, setup.masks[k]
    a, b, Sa, Sb, one = t.rows(fit), t.rows(~fit), setup.S[fit], setup.S[~fit], setup.probes()
    rng = np.random.default_rng([A.SEED, setup.seeds[k]])

    def both(model, S=setup.S):
        model = model.fit(S[fit], a.family, a.category, a.Q, a.C)
        return model.predict(S[fit], a.family, a.category), model.predict(S[~fit], b.family, b.category), model

    guesses = {PRIMARY: both(Logistic())}
    if setup.full:
        guesses |= {"category_probe": both(Category()), "shuffled": both(Logistic(), shuffled(setup.S, t.family, rng)),
                    "boosted": both(Boosted()), "levels": both(Levels())}
        if setup.S2 is not None:
            guesses["two_probes"] = both(Logistic(), np.c_[setup.S, setup.S2])
    out = {"policies": {}, "fixed_price": {}}
    for workload in WORKLOADS:
        keep_a, keep = R.of_workload(a.family, workload), R.of_workload(b.family, workload)
        fitted, rows, found, fixed = a.rows(keep_a), b.rows(keep), {}, {}
        for name, (on_fitted, on_held, _) in guesses.items():
            probes = setup.probes(two=name == "two_probes")
            points, chosen, single = plans(on_held[0][keep], on_held[1][keep], rows, probes, workload)
            found[name] = R.summarize(points, single, rows.ref, A.GRID if name == PRIMARY else None, FRACTIONS)
            if name == PRIMARY and setup.full:
                found["random"] = R.summarize(random_points(chosen, rows, probes, workload), single, rows.ref,
                                              fractions=FRACTIONS)
                fixed["escalation"] = fixed_price([x[keep_a] for x in on_fitted], fitted, [x[keep] for x in on_held],
                                                  rows, probes, workload)
            if name == "category_probe":
                sides = [x[keep_a] for x in on_fitted], fitted, [x[keep] for x in on_held], rows
                fixed |= {"category_probe": fixed_price(*sides, one, workload),
                          "category": fixed_price(*sides, (), workload)}
        found["category"] = R.score_policy("category", fitted, rows, workload, A.GRID, FRACTIONS)
        out["policies"][workload], out["fixed_price"][workload] = found, fixed
    if setup.full:
        out["prediction"] = {name: prediction_quality(guesses[name][1], b, one) for name in (PRIMARY, "category_probe")}
        out["guarantee"] = guarantee(Sa, a, Sb, b, one[0], rng)
    if setup.second is not None:
        out["second"] = on_second_answers(setup, k, guesses[PRIMARY][2], a)
    return out


def on_second_answers(setup: Setup, k: int, model, a: Table) -> dict:
    """The policy that was fitted on first answers, on the held-out tasks that have a second answer. It reads the
    signals of the probe's second answer and is scored on every arm's second answer."""
    two, out = setup.second, {}
    here = ~setup.masks[k][two.has]  # of the tasks with a second answer, the ones that were not fitted
    b, Sb = two.table.rows(here), two.S[here]
    Qh, Ch = model.predict(Sb, b.family, b.category)
    for workload in WORKLOADS:
        keep = R.of_workload(b.family, workload)
        rows = b.rows(keep)
        points, _, single = plans(Qh[keep], Ch[keep], rows, setup.probes(), workload)
        direct = R.policy_points(*R.predict("category", a.rows(R.of_workload(a.family, workload)), rows), rows,
                                 workload)[0]
        out[workload] = {"escalation": R.summarize(points, single, rows.ref, fractions=FRACTIONS),
                         "category": R.summarize(direct, single, rows.ref, fractions=FRACTIONS), "tasks": len(rows.Q)}
    return out


_setup: Setup | None = None


def _start(setup: Setup) -> None:
    global _setup
    _setup = setup


def _score(k: int) -> dict:
    return score_split(_setup, k)


def score_splits(setup: Setup, workers: int = 5) -> list[dict]:
    if workers == 1:
        return [score_split(setup, k) for k in range(len(setup.masks))]
    with ProcessPoolExecutor(workers, initializer=_start, initargs=(setup,)) as pool:
        return list(pool.map(_score, range(len(setup.masks))))


# The interval of the number: the whole pipeline again on resampled tasks, as for Gate 2B's headline


@dataclass(frozen=True)
class Resamples:
    """One resample draws the tasks with replacement inside each family, splits them ten times with all copies of a
    task on one side, and fits and scores the primary policy on each split. The draws are those of
    `routing.Pipeline` with the same seed, so the category router in them is Gate 2B's."""

    table: Table
    S: np.ndarray
    seed: int = A.SEED
    share: float = BANK_FIT_FRACTION

    def once(self, number: int) -> np.ndarray:
        t, rows = self.table, np.arange(len(self.table.family))
        sides = R.resampled_sides(t.family, self.share, np.random.default_rng([self.seed, number]), True)
        probes = (t.names.index(PROBE),)
        found = []
        for fit, out in zip(*sides, strict=True):
            fit, out = np.repeat(rows, fit.astype(int)), np.repeat(rows, out.astype(int))
            found.append(primary(t.rows(fit), self.S[fit], t.rows(out), self.S[out], probes))
        return np.mean(found, axis=0)


_resamples: Resamples | None = None


def _start_resamples(resamples: Resamples) -> None:
    global _resamples
    _resamples = resamples


def _draws(numbers: range) -> np.ndarray:
    return np.array([_resamples.once(n) for n in numbers])


def bootstrap(resamples: Resamples, number: int, workers: int = 5) -> np.ndarray:
    """(resamples, workloads, [escalation, category, mix], budgets). Each resample has its own seed, so the number
    of workers cannot change the result."""
    parts = [range(a, min(a + 10, number)) for a in range(0, number, 10)]
    if workers == 1:
        _start_resamples(resamples)
        return np.concatenate([_draws(p) for p in parts])
    with ProcessPoolExecutor(workers, initializer=_start_resamples, initargs=(resamples,)) as pool:
        return np.concatenate(list(pool.map(_draws, parts)))


# Tables that fit nothing


def ceiling(first: Table, second: Table) -> list[dict]:
    """An oracle that knows every arm's first answer, scored on first and on second answers. No policy that reads
    signals can do better than this on answers it has not seen. With and without the probe paid on every task."""
    out = []
    for workload in WORKLOADS:
        keep = R.of_workload(first.family, workload)
        a, b = first.rows(keep), second.rows(keep)
        for name, probes in (("direct", ()), ("escalation", (a.names.index(PROBE),))):
            for answers, scored in (("first", a), ("second", b)):
                w = R.weights(scored.family, workload)[:, None]
                chosen = frontier.assignments(a.Q * w, added(a.C, probes) * w, a.ref)
                single = np.c_[(scored.C * w).mean(0), (scored.Q * w).mean(0)]
                found = R.summarize(frontier.points(chosen, scored.Q * w, total(scored, probes) * w), single,
                                    scored.ref, fractions=FRACTIONS)
                out += [{"workload": workload, "oracle": name, "scored_on": answers, "budget": f, "tasks": len(a.Q),
                         "quality": found["router"][i], "mix": found["mix"][i], "gain": found["gain"][i]}
                        for i, f in enumerate(FRACTIONS)]
    return out


def by_thinking(t: Table, thinking: np.ndarray) -> list[dict]:
    """Why escalation pays or does not: the tasks of a family in tenths of the probe's thinking length, with every
    arm's accuracy, its cost against its own mean, and what escalating to it gains per dollar it adds."""
    probe, out = t.names.index(PROBE), []
    for f in np.unique(t.family):
        mine = np.flatnonzero(t.family == f)
        order = mine[np.argsort(thinking[mine], kind="stable")]
        for tenth, rows in enumerate(np.array_split(order, TENTHS)):
            base = t.Q[rows, probe].mean()
            for j, name in enumerate(t.names):
                gain, cost = t.Q[rows, j].mean() - base, t.C[rows, j].mean()
                out.append({"family": f, "tenth": tenth + 1, "tasks": len(rows), "arm": name,
                            "thinking_from": float(thinking[rows].min()), "thinking_to": float(thinking[rows].max()),
                            "quality": float(t.Q[rows, j].mean()), "cost_usd": float(cost),
                            "cost_against_own_mean": float(cost / t.C[mine, j].mean()),
                            "gain_over_probe": float(gain),
                            "points_per_dollar": None if j == probe else float(100 * gain / cost)})
    return out


def asked_twice(first: Table, second: Table, differ: np.ndarray) -> list[dict]:
    """When the probe's two answers to a task differ, how often is each right, and each stronger arm? A table, not a
    policy. `differ` says where the two answers differ, as far as that shows without a grade."""
    probe, out = first.names.index(PROBE), []
    for f in np.unique(first.family):
        for name, rows in (("differ", (first.family == f) & differ), ("agree", (first.family == f) & ~differ)):
            row = {"family": f, "answers": name, "tasks": int(rows.sum()),
                   "share_of_tasks": float(rows.sum() / (first.family == f).sum())}
            if rows.any():
                row |= {"first_right": float(first.Q[rows, probe].mean()),
                        "second_right": float(second.Q[rows, probe].mean()),
                        "arms_right": {n: float(first.Q[rows, j].mean()) for j, n in enumerate(first.names)}}
            out.append(row)
    return out
