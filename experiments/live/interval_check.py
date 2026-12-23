"""Which bootstrap interval can be trusted for a router's gain? Writes results/live/interval_check.json.

Everything here is made up. It says nothing about any model. It was run before the first evaluation answer existed,
to fix how the interval of the headline is computed (docs/live/ANALYSIS-PLAN-2B.md). When the main run grew from 1,500
to 4,000 MMLU-Pro tasks, the same check was run at the new size (interval_check_4000.json), again before its first
answer. Name a size to run that one only.

Many datasets are drawn from worlds with a known truth. They have the real tasks' categories and six options priced
and shaped like the pilot's arms. In some worlds the options' strengths differ between categories, so there is
something to route on. In others only the difficulty and the price of a category do. With 1,500 tasks a router cannot
use that, and with 4,000 it can, a little. So the larger size also has a world in which all categories are alike and
there is nothing to find. A claim is false if the world's true gain is not above zero. For each dataset the headline is
computed with its interval, in three versions, and compared with the mean headline of that world:

  apart      copies of a resampled task may fall on both sides of a split, plain percentiles
  together   all copies stay on one side, plain percentiles
  centered   together, and then moved so that the mean of the resamples is the estimate
"""

import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import norm

from tollgate.live import routing as R
from tollgate.live.analysis import FIRST, SECOND
from tollgate.live.evaluation import tasks_of
from tollgate.results import Run

DATASETS, RESAMPLES = 60, 60
WORKERS = 3  # does not change any number. Each takes about 300 MB, and this Mac was short of memory
FILES = {1500: "live/interval_check", 4000: "live/interval_check_4000"}  # by the number of MMLU-Pro tasks
# How much an option's strength differs between categories, on the probit scale, and the seed of the world.
WORLDS = ((0.0, 7), (0.0, 8), (0.15, 7), (0.15, 8), (0.30, 7), (0.30, 8))
ALIKE = ((None, 7), (None, 8))  # every category has the same strengths and prices. The seeds only draw other datasets
# The six arms of that day. The menu lost one on Dec 23, and nothing here depends on their names.
OPTIONS = ("haiku-off", "haiku-med", "haiku-high", "sonnet-low", "sonnet-med", "opus-xhigh")
MENU = {"six": (OPTIONS, "opus-xhigh")}
HEADLINE = R.Question("six", "category", "pooled")
AT = [R.FRACTIONS.index(FIRST), R.FRACTIONS.index(SECOND)]
QUALITY = {"mmlu_pro": (.85, .89, .90, .93, .935, .96), "livecodebench": (.80, .875, .89, .94, .935, .945)}
COST = {"mmlu_pro": (.00033, .00045, .0009, .0080, .0085, .0174),
        "livecodebench": (.00039, .0013, .0026, .0071, .0076, .0203)}
SHARED = 0.75  # of an option's luck on a task is the task itself, so the options fail on the same tasks


class World:
    def __init__(self, tau: float | None, seed: int, mmlu: int):
        tasks, rng = tasks_of("eval"), np.random.default_rng(seed)
        tasks = tasks[(tasks["family"] != "mmlu_pro") | (tasks["order"] < mmlu)]
        self.family, self.category = (tasks[c].to_numpy(str) for c in ("family", "category"))
        names, self.code = np.unique(self.category, return_inverse=True)
        family = [n.split(":")[0] for n in names]
        level, own = rng.normal(size=(len(names), 1)), rng.normal(size=(len(names), len(OPTIONS)))
        price = np.exp(0.25 * rng.normal(size=(len(names), 1)))
        if tau is None:
            family, level, tau, price = ["mmlu_pro"] * len(names), 0 * level, 0, 1
        self.strength = norm.ppf([QUALITY[f] for f in family]) + 0.35 * level + tau * own
        self.cost = np.array([COST[f] for f in family]) * price

    def draw(self, seed: int) -> R.Table:
        rng, n, m = np.random.default_rng(seed), len(self.code), len(OPTIONS)
        luck = np.sqrt(SHARED) * rng.normal(size=(n, 1)) + np.sqrt(1 - SHARED) * rng.normal(size=(n, m))
        cost = self.cost[self.code] * np.exp(0.5 * rng.normal(size=(n, 1)) + 0.3 * rng.normal(size=(n, m)))
        return R.Table(OPTIONS, OPTIONS.index("opus-xhigh"), (luck < self.strength[self.code]).astype(float), cost,
                       self.family, self.category)


def one_dataset(job: tuple[float | None, int, int, int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The estimate, and the resamples of both kinds, at the two budgets of the headline."""
    tau, world, number, mmlu = job
    t = World(tau, world, mmlu).draw(10_000 * world + number)
    codes, family = R.category_codes(t)
    masks = R.split_masks(t.family).astype(float)
    kinds = [R.Pipeline(t, MENU, (HEADLINE,), seed=number, together=k) for k in (False, True)]
    estimate = kinds[1].answer(R.sums(codes, family, t.Q, t.C, masks, 1 - masks), HEADLINE)[2, AT]
    return estimate, *(np.array([p.once(r)[0, 2][AT] for r in range(RESAMPLES)]) for p in kinds)


def verdict(low: np.ndarray, high: np.ndarray, truth: float) -> dict:
    return {"covers_the_truth": float(((low <= truth) & (truth <= high)).mean()),
            "claims_a_gain": float((low > 0).mean())}


def check(mmlu: int) -> None:
    worlds = WORLDS if mmlu == 1500 else WORLDS + ALIKE
    run = Run(__file__, seeds={"worlds": [w for _, w in worlds], "datasets": f"0..{DATASETS - 1}"})
    jobs = [(*w, d, mmlu) for w in worlds for d in range(DATASETS)]
    with ProcessPoolExecutor(WORKERS) as pool:
        found = list(pool.map(one_dataset, jobs, chunksize=4))
    rows = []
    for i, (tau, world) in enumerate(worlds):
        mine = found[i * DATASETS:(i + 1) * DATASETS]
        for b, budget in enumerate((FIRST, SECOND)):
            estimate = np.array([e[b] for e, _, _ in mine])
            truth = float(estimate.mean())
            row = {"category_effect": tau, "world": world, "budget": budget, "mean_gain": truth,
                   "sd_of_the_estimate": float(estimate.std(ddof=1))}
            for name, k in (("apart", 1), ("together", 2)):
                draws = np.array([m[k][:, b] for m in mine])
                low, high = np.percentile(draws, [2.5, 97.5], axis=1)
                row[name] = {**verdict(low, high, truth), "shift": float((draws.mean(1) - estimate).mean()),
                             "sd_of_the_resamples": float(draws.std(1, ddof=1).mean())}
                if name == "together":
                    move = estimate - draws.mean(1)
                    row["centered"] = verdict(low + move, high + move, truth)
            rows.append(row)
    nothing = [r for r in rows if r["mean_gain"] <= 0]
    summary = {name: {"covers_the_truth": [min(r[name]["covers_the_truth"] for r in rows),
                                           float(np.mean([r[name]["covers_the_truth"] for r in rows]))],
                      "false_claims": [float(np.mean([r[name]["claims_a_gain"] for r in nothing])),
                                       max(r[name]["claims_a_gain"] for r in nothing)]}
               for name in ("apart", "together", "centered")}
    run.write(FILES[mmlu], {
        "made_up": True, "datasets_per_world": DATASETS, "resamples": RESAMPLES, "splits_per_resample":
        R.RESAMPLE_SPLITS, "summary": summary, "summary_reads": "covers_the_truth: lowest and mean over all worlds. "
        "false_claims: mean and largest over the worlds and budgets whose true gain is not above zero. A "
        "category_effect of null: all categories are alike", "rows": rows})
    for name, s in summary.items():
        print(f"{mmlu:,} MMLU-Pro tasks, {name:9s} covers the truth in {s['covers_the_truth'][0]:.0%} to "
              f"{s['covers_the_truth'][1]:.0%} "
              f"(lowest, mean), false claims {s['false_claims'][0]:.1%} (largest {s['false_claims'][1]:.1%})")


if __name__ == "__main__":
    for size in [int(a) for a in sys.argv[1:]] or FILES:
        check(size)
