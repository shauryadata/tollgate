"""Does a router beat the best mix of single arms on tasks it was not fitted on, and by how much?

Written and tested before any evaluation answer existed. docs/live/ANALYSIS-PLAN-2B.md says what is computed and why.
The optimizer, the frontier, the group-mean predictor, and the splits are the verified ones of Gate 1. This module
only decides which rows they get.

Weights. A workload may count some tasks more than others. The problem is linear, so a task of weight w is a row of
quality and cost multiplied by w. The dual rule compares options inside a row, so it does not notice, and every plain
mean over the rows becomes a weighted mean.

Two paths. The reported values come from Gate 1's functions, task by task. The bootstrap needs tens of thousands of
fits, so it works with one row per category, which is exact for a router that treats a category alike. `check_paths`
compares the two on the real data every time.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace

import numpy as np

from tollgate.data.splits import BANK_FIT_FRACTION, BANK_SEEDS, bank_split
from tollgate.evaluate import frontier
from tollgate.optim import dual
from tollgate.predict.group_mean import GroupMean

FAMILY_SIZE = {"mmlu_pro": 11904, "livecodebench": 967}  # in the bank's evaluation split
WORKLOADS = {"pooled": ("mmlu_pro", "livecodebench"), "mmlu_pro": ("mmlu_pro",), "livecodebench": ("livecodebench",)}
ROUTERS = ("family", "category")
FRACTIONS = frontier.FRACTIONS
RESAMPLE_SPLITS = 10


@dataclass(frozen=True)
class Table:
    """Quality and list cost of every option on every task, in the fixed order of the tasks."""

    names: tuple[str, ...]
    ref: int  # the option whose mean cost is 100% of the budget
    Q: np.ndarray
    C: np.ndarray
    family: np.ndarray
    category: np.ndarray  # the family with its subset, so two families never share a category

    def rows(self, keep: np.ndarray) -> Table:
        return replace(self, Q=self.Q[keep], C=self.C[keep], family=self.family[keep], category=self.category[keep])

    def menu(self, names: tuple[str, ...], ref: str) -> Table:
        columns = [self.names.index(n) for n in names]
        return replace(self, names=tuple(names), ref=names.index(ref), Q=self.Q[:, columns], C=self.C[:, columns])

    def keys(self, router: str) -> np.ndarray:
        return self.family if router == "family" else self.category


def stack(a: Table, b: Table) -> Table:
    """The tasks of both tables, for the same options."""
    if a.names != b.names or a.ref != b.ref:
        raise ValueError("the tables have other options")
    return replace(a, Q=np.vstack([a.Q, b.Q]), C=np.vstack([a.C, b.C]), family=np.concatenate([a.family, b.family]),
                   category=np.concatenate([a.category, b.category]))


def weights(family: np.ndarray, workload: str) -> np.ndarray:
    """One weight per row, with mean 1. In the pooled workload a family counts as much as it does in the bank."""
    w = np.ones(len(family))
    if workload == "pooled":
        for name, size in FAMILY_SIZE.items():
            mine = family == name
            w[mine] = size / sum(FAMILY_SIZE.values()) * len(family) / max(mine.sum(), 1)
    return w


def of_workload(family: np.ndarray, workload: str) -> np.ndarray:
    return np.isin(family, WORKLOADS[workload])


# One fit, scored on other tasks


def predict(router: str, fit: Table, score: Table) -> tuple[np.ndarray, np.ndarray]:
    if router == "oracle":
        return score.Q, score.C
    return GroupMean().fit(fit.keys(router), fit.Q, fit.C).predict(score.keys(router))


def saving(hull: np.ndarray, mix: np.ndarray, budget: float) -> tuple[float, float, bool | None]:
    """How much less the policy pays than the best mix of single options, for the quality it delivers at a budget.

    That quality is read off the policy's frontier at the budget. The policy pays the budget for it, or less where its
    frontier has ended below the budget. The mix pays the lowest cost at which it reaches the same quality. The saving
    is 1 minus the first over the second. Returns the saving, what the mix pays, and whether the mix reaches that
    quality at any cost. If it does not, or if the budget buys no plan at all, the first two are not numbers.
    """
    quality = frontier.q_at_cost(hull, budget)
    if np.isnan(quality):
        return float("nan"), float("nan"), None
    needed = frontier.cost_for_q(mix, quality)
    if not np.isfinite(needed):
        return float("nan"), float("nan"), False
    return 1 - min(budget, frontier.cost_for_q(hull, quality)) / needed, needed, True


def summarize(points: np.ndarray, single: np.ndarray, ref: int, grid: np.ndarray | None = None,
              fractions: tuple[float, ...] = FRACTIONS) -> dict:
    """What a policy delivers at each budget, next to the best mix of single options. None means not feasible.

    `grid` adds both curves at these shares of the reference's cost, for the figures.
    """
    hull = frontier.upper_envelope(points)
    s = frontier.summary(hull, single, ref, fractions=fractions, below_ref=())
    mix = frontier.upper_envelope(single)
    saved = [saving(hull, mix, f * single[ref, 0]) for f in fractions]
    out = {"router": [s[f"quality_at_{f * 100:g}pct"] for f in fractions],
           "mix": [s[f"single_mix_quality_at_{f * 100:g}pct"] for f in fractions],
           "gain": [s[f"gain_over_single_mix_at_{f * 100:g}pct"] for f in fractions],
           "saving": [v for v, _, _ in saved], "mix_reaches": [r for _, _, r in saved],
           # what the mix pays for the policy's quality, as a share of the reference's cost
           "needed": [c / single[ref, 0] for _, c, _ in saved]}
    if grid is not None:
        out |= {"router_curve": [frontier.q_at_cost(hull, g * single[ref, 0]) for g in grid],
                "mix_curve": [frontier.q_at_cost(mix, g * single[ref, 0]) for g in grid]}
    return out


def policy_points(Qh: np.ndarray, Ch: np.ndarray, score: Table, workload: str) -> tuple[np.ndarray, np.ndarray]:
    """Sweep the price on these predictions and score every plan on the table's own values.

    Returns the plans as (mean cost, mean quality), and the same for each single option.
    """
    w = weights(score.family, workload)[:, None]
    A = frontier.assignments(Qh * w, Ch * w, score.ref)
    single = np.c_[(score.C * w).mean(0), (score.Q * w).mean(0)]
    return frontier.points(A, score.Q * w, score.C * w), single


def score_policy(router: str, fit: Table | None, score: Table, workload: str, grid: np.ndarray | None = None,
                 fractions: tuple[float, ...] = FRACTIONS) -> dict:
    """Fit on some tasks, then sweep the price and score every plan on the others."""
    points, single = policy_points(*predict(router, fit, score), score, workload)
    return summarize(points, single, score.ref, grid, fractions)


# The same, one row per category, for many splits at once


@dataclass(frozen=True)
class Sums:
    """Per split and category: how many rows were fitted and held out, and the sums of quality and cost over them."""

    fit_n: np.ndarray  # (splits, categories)
    fit_q: np.ndarray  # (splits, categories, options)
    fit_c: np.ndarray
    out_n: np.ndarray
    out_q: np.ndarray
    out_c: np.ndarray
    family: np.ndarray  # of each category

    def menu(self, columns: list[int]) -> Sums:
        return replace(self, **{k: getattr(self, k)[:, :, columns] for k in ("fit_q", "fit_c", "out_q", "out_c")})

    def only(self, workload: str) -> Sums:
        keep = of_workload(self.family, workload)
        return replace(self, family=self.family[keep], **{k: getattr(self, k)[:, keep] for k in (
            "fit_n", "fit_q", "fit_c", "out_n", "out_q", "out_c")})


def category_codes(table: Table) -> tuple[np.ndarray, np.ndarray]:
    """A number for each row's category, and the family of each category."""
    names, first, codes = np.unique(table.category, return_index=True, return_inverse=True)
    return codes, table.family[first]


def sums(codes: np.ndarray, family: np.ndarray, Q: np.ndarray, C: np.ndarray, fit: np.ndarray,
         out: np.ndarray) -> Sums:
    """`fit` and `out` say how often each row counts on each side, one line per split."""
    splits, groups = len(fit), len(family)
    place = (np.arange(splits)[:, None] * groups + codes).ravel()

    def add(rows: np.ndarray) -> np.ndarray:
        return np.bincount(place, weights=rows.ravel(), minlength=splits * groups).reshape(splits, groups)

    def matrix(side: np.ndarray, X: np.ndarray) -> np.ndarray:
        return np.stack([add(side * X[:, j]) for j in range(X.shape[1])], axis=2)

    return Sums(add(fit), matrix(fit, Q), matrix(fit, C), add(out), matrix(out, Q), matrix(out, C), family)


def assign_at_every_price(Qh: np.ndarray, Cn: np.ndarray) -> np.ndarray:
    """`dual.assign` at all of `frontier.PRICES` in two calls. Arrays are (splits, categories, options).

    The price is multiplied into the cost first. That changes neither the score nor the order of the costs, except at
    price 0, which gets its own call because its ties go to the cheaper option.
    """
    splits, groups, options = Qh.shape
    free = dual.assign(Qh.reshape(-1, options), Cn.reshape(-1, options), frontier.PRICES[0])
    priced = frontier.PRICES[1:, None, None] * Cn[:, None]
    rest = dual.assign(np.broadcast_to(Qh[:, None], priced.shape).reshape(-1, options),
                       priced.reshape(-1, options), 1.0)
    return np.concatenate([free.reshape(splits, 1, groups), rest.reshape(splits, -1, groups)], axis=1)


def score_sums(s: Sums, router: str, workload: str, ref: int, fractions: tuple[float, ...] = FRACTIONS) -> list[dict]:
    """`score_policy` for every split of `s`."""
    s = s.only(workload)
    member = (np.unique(s.family)[:, None] == s.family).astype(float)  # (families, categories)
    if router == "family":
        fit_n = (s.fit_n @ member.T) @ member
        fit_q, fit_c = (np.einsum("sgj,fg,fh->shj", X, member, member) for X in (s.fit_q, s.fit_c))
    else:
        fit_n, fit_q, fit_c = s.fit_n, s.fit_q, s.fit_c
    seen, n = fit_n[:, :, None] > 0, np.maximum(fit_n, 1)[:, :, None]
    everyone = np.maximum(s.fit_n.sum(1), 1)[:, None, None]
    # As in GroupMean, a category that was never fitted gets the mean of all fitted rows.
    Qh = np.where(seen, fit_q / n, s.fit_q.sum(1, keepdims=True) / everyone)
    Ch = np.where(seen, fit_c / n, s.fit_c.sum(1, keepdims=True) / everyone)

    in_family = (s.out_n @ member.T) @ member  # held-out rows of the category's family
    size = np.array([FAMILY_SIZE[f] for f in s.family], float)
    share = size / sum(FAMILY_SIZE[f] for f in np.unique(s.family)) / np.maximum(in_family, 1)
    out_q, out_c = s.out_q * share[:, :, None], s.out_c * share[:, :, None]
    unit = ((s.out_n * share)[:, :, None] * Ch).sum(1)[:, ref]
    A = assign_at_every_price(Qh, Ch / unit[:, None, None])
    split, group = np.arange(len(A))[:, None, None], np.arange(A.shape[2])
    cost, quality = out_c[split, group, A].sum(2), out_q[split, group, A].sum(2)
    single = np.stack([out_c.sum(1), out_q.sum(1)], axis=2)
    return [summarize(np.c_[cost[k], quality[k]], single[k], ref, fractions=fractions) for k in range(len(A))]


# Protocols


def split_masks(family: np.ndarray, seeds=BANK_SEEDS, share: float = BANK_FIT_FRACTION) -> np.ndarray:
    """One line per seed: which tasks are fitted. The splits are those of Gate 1."""
    return np.array([bank_split(family, seed, share) for seed in seeds])


def resample(family: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Row numbers drawn with replacement inside each family, as many as there were."""
    return np.concatenate([rng.choice(np.flatnonzero(family == f), (family == f).sum()) for f in np.unique(family)])


def resampled_sides(family: np.ndarray, share: float, rng: np.random.Generator,
                    together: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """How often each task counts on the fitted and on the held-out side, for ten splits of one resample.

    A task that was drawn twice counts twice. `together` keeps its copies on the same side, so that no task is both
    fitted and scored.
    """
    drawn = resample(family, rng)
    seeds = rng.integers(2**32, size=RESAMPLE_SPLITS)
    if together:
        times = np.bincount(drawn, minlength=len(family)).astype(float)
        there = np.flatnonzero(times)
        fit = np.zeros((RESAMPLE_SPLITS, len(family)))
        fit[:, there] = split_masks(family[there], seeds, share)
        return fit * times, (1 - fit) * times
    masks = split_masks(family[drawn], seeds, share)
    fit = np.array([np.bincount(drawn[m], minlength=len(family)) for m in masks], float)
    return fit, np.bincount(drawn, minlength=len(family)) - fit


# The interval


@dataclass(frozen=True)
class Question:
    """One gain that gets an interval: a menu of options and a router on a workload."""

    menu: str
    router: str
    workload: str


@dataclass(frozen=True)
class Pipeline:
    """Everything one resample needs. It is sent to the worker processes once."""

    table: Table
    menus: dict[str, tuple[tuple[str, ...], str]]  # name: (options, reference)
    questions: tuple[Question, ...]
    seed: int
    share: float = BANK_FIT_FRACTION
    together: bool = True
    calibration: np.ndarray | None = None  # for the cold start: the rows to fit on. The others are scored
    fractions: tuple[float, ...] = FRACTIONS  # the budgets, as shares of the reference's cost
    keys: tuple[str, ...] = ("router", "mix", "gain")  # what is kept of every split

    def once(self, number: int) -> np.ndarray:
        """Resample, split ten times, fit, solve, score. Returns (questions, keys, budgets)."""
        t = self.table
        codes, family = category_codes(t)
        rng = np.random.default_rng([self.seed, number])
        if self.calibration is None:
            sides = resampled_sides(t.family, self.share, rng, self.together)
        else:  # calibration and evaluation tasks are drawn apart, and there is nothing to split
            part = np.char.add(t.family, np.where(self.calibration, " cal", " eval"))
            times = np.bincount(resample(part, rng), minlength=len(part)).astype(float)
            sides = (times * self.calibration)[None], (times * ~self.calibration)[None]
        s = sums(codes, family, t.Q, t.C, *sides)
        return np.array([self.answer(s, q) for q in self.questions])

    def answer(self, s: Sums, q: Question) -> np.ndarray:
        """The mean over the splits. A budget that some split cannot meet is not a number."""
        names, ref = self.menus[q.menu]
        found = score_sums(s.menu([self.table.names.index(n) for n in names]), q.router, q.workload, names.index(ref),
                           self.fractions)
        return self.mean_of_splits(found)

    def mean_of_splits(self, found: list[dict]) -> np.ndarray:
        return mean_of_splits(found, self.keys)


AMONG_REACHED = ("saving", "needed")  # exist only in the splits where the mix reaches the policy's quality


def mean_of_splits(found: list[dict], keys: tuple[str, ...]) -> np.ndarray:
    """(keys, budgets). A budget that some split cannot meet is not a number. A saving is the mean of the splits
    that have one."""
    values = np.array([[r[k] for k in keys] for r in found], float)
    out = values.mean(0)
    for i, key in enumerate(keys):
        if key in AMONG_REACHED:
            have = np.isfinite(values[:, i])
            out[i] = np.where(have.any(0), np.where(have, values[:, i], 0).sum(0) / np.maximum(have.sum(0), 1), np.nan)
    return out


_pipeline: Pipeline | None = None


def _start(pipeline: Pipeline) -> None:
    global _pipeline
    _pipeline = pipeline


def _draws(numbers: range) -> np.ndarray:
    return np.array([_pipeline.once(n) for n in numbers])


def bootstrap(pipeline: Pipeline, resamples: int, workers: int = 5) -> np.ndarray:
    """(resamples, questions, [router, mix, gain], budgets). Each resample has its own seed, so the number of
    workers cannot change the result."""
    parts = [range(a, min(a + 20, resamples)) for a in range(0, resamples, 20)]
    if workers == 1:
        _start(pipeline)
        return np.concatenate([_draws(p) for p in parts])
    with ProcessPoolExecutor(workers, initializer=_start, initargs=(pipeline,)) as pool:
        return np.concatenate(list(pool.map(_draws, parts)))


def interval(draws: np.ndarray, estimate: float) -> dict:
    """The middle 95% of the resamples, moved so that their mean is the estimate.

    A resample leaves out about a third of the tasks and repeats others. Its routers learn from fewer different tasks
    than the real one, so they gain less. How far the resamples scatter is informative, where they lie is not.
    experiments/live/interval_check.py shows both on made-up data. The unmoved percentiles are kept as `raw`.
    Resamples without the number are counted and left out.
    """
    ok = draws[np.isfinite(draws)]
    if not len(ok) or estimate is None:
        return {"low": None, "high": None, "raw_low": None, "raw_high": None, "shift": None, "missing": 1.0}
    raw, shift = np.percentile(ok, [2.5, 97.5]), float(estimate - ok.mean())
    return {"low": float(raw[0] + shift), "high": float(raw[1] + shift), "raw_low": float(raw[0]),
            "raw_high": float(raw[1]), "shift": shift, "missing": float(1 - len(ok) / len(draws))}
