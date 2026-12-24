"""Does the code of Gate 2C find a gain that is there, and none where there is none?
Writes results/live/escalation_check.json.

Everything here is made up. It says nothing about any model. It was run before parts B and C read an evaluation row,
as experiments/live/interval_check.py was run before Gate 2B's headline. Four questions:

  nothing    The probe's signals are noise. Does the escalation router gain nothing over the category router?
  something  The signals say how hard a task is. Does it gain, and does the interval of the gain behave?
  known      Two arms and a signal that says exactly when the probe is wrong. The gain has a closed form. Is it found?
             And does escalating at random land on the line between the two arms?
  saving     A router whose plans are the single arms is the best mix. Is its saving at equal quality zero?

The first two worlds have the real tasks' families and categories and five options priced and shaped like Gate 2B's
arms. A claim is false if the world's mean gain is not above zero.
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import norm

from tollgate.evaluate import frontier
from tollgate.live import effort as F
from tollgate.live import escalation as X
from tollgate.live import routing as R
from tollgate.live.evaluation import CLAUDE5, tasks_of
from tollgate.results import Run

DATASETS, RESAMPLES, FULL = 20, 40, 3  # per world: datasets, resamples of each, and datasets that get every control
WORKERS = 4  # does not change any number
WORLDS = {"nothing": 0.0, "something": 0.8}  # how much of a task's difficulty the probe's signals show
AT = [F.FRACTIONS.index(F.FIRST), F.FRACTIONS.index(F.SECOND)]
QUALITY = {"mmlu_pro": (.85, .87, .90, .91, .95), "livecodebench": (.78, .80, .88, .89, .94)}
COST = {"mmlu_pro": (.0004, .0008, .006, .008, .017), "livecodebench": (.0012, .0025, .007, .0075, .020)}
SHARED = 0.75  # of an option's luck on a task is the task itself, so the options fail on the same tasks
SLOPE = 0.5  # a harder task costs more on every arm
TWO = {"right": (0.70, 0.95), "cost": (1.0, 10.0), "tasks": 6000}


def realistic(signal: float, seed: int) -> tuple[R.Table, np.ndarray]:
    """Five arms on the real tasks' categories. `signal` is the correlation of what the probe shows with how hard
    the task is. At 0 its thinking length and its public tests are noise."""
    tasks, rng = tasks_of("eval"), np.random.default_rng(seed)
    family, category = (tasks[c].to_numpy(str) for c in ("family", "category"))
    n, m = len(family), len(CLAUDE5)
    names, code = np.unique(category, return_inverse=True)
    of = [x.split(":")[0] for x in names]
    world = np.random.default_rng(7)  # the categories' strengths are the same in every dataset
    strength = norm.ppf([QUALITY[f] for f in of]) + 0.35 * world.normal(size=(len(names), 1))
    hard = rng.normal(size=(n, 1))
    luck = np.sqrt(SHARED) * hard + np.sqrt(1 - SHARED) * rng.normal(size=(n, m))
    Q = (luck < strength[code]).astype(float)
    C = np.array([COST[f] for f in of])[code] * np.exp(SLOPE * hard + 0.3 * rng.normal(size=(n, m)))
    seen = signal * hard[:, 0] + np.sqrt(1 - signal**2) * rng.normal(size=n)
    thinking, coding = np.exp(6 + 0.8 * seen), family == "livecodebench"
    passed = (rng.random(n) < np.where(Q[:, 0] > 0, 0.5 + 0.45 * signal, 0.5)) * coding
    S = np.c_[np.log1p(thinking), np.log1p(thinking + 50), np.log1p(300 + 50 * rng.random(n)), np.ones(n),
              np.zeros(n), np.ones(n), passed, passed, np.zeros(n)]
    return R.Table(CLAUDE5, CLAUDE5.index("opus-xhigh"), Q, C, family, category), S


def two_arms(seed: int) -> tuple[R.Table, np.ndarray]:
    """A probe and one strong arm, the same in both families and with one category in each. One signal says exactly
    whether the probe is right."""
    rng, n = np.random.default_rng(seed), TWO["tasks"]
    Q = (rng.random((n, 2)) < TWO["right"]).astype(float)
    C = np.tile(TWO["cost"], (n, 1))
    S = np.zeros((n, len(X.SIGNALS)))
    S[:, X.SIGNALS.index("parsed")] = Q[:, 0]
    family = np.where(np.arange(n) < 3 * n // 4, "mmlu_pro", "livecodebench")
    return R.Table((X.PROBE, "opus-xhigh"), 1, Q, C, family, np.char.add(family, ":all")), S


def known_gain(fraction: float) -> float:
    """What the best escalation rule gains over the best mix of the two arms, in the two-arm world."""
    (p, q), (c0, c1) = TWO["right"], TWO["cost"]
    budget = fraction * c1
    escalated = min((budget - c0) / c1, 1 - p)  # only tasks the probe got wrong, as many as the budget pays for
    return (p + escalated * q) - (p + (budget - c0) / (c1 - c0) * (q - p))


def one_dataset(job: tuple[str, int]) -> dict:
    """The gain of the escalation router over the category router with its resamples, at the two budgets."""
    name, number = job
    t, S = realistic(WORLDS[name], 1000 * list(WORLDS).index(name) + number)
    masks, probe = R.split_masks(t.family), (t.names.index(X.PROBE),)
    found = np.array([X.primary(t.rows(m), S[m], t.rows(~m), S[~m], probe) for m in masks])[:, 0].mean(0)
    pipeline = X.Resamples(t, S, seed=number)
    draws = np.array([pipeline.once(r)[0] for r in range(RESAMPLES)])
    out = {"estimate": (found[0] - found[1])[AT], "draws": (draws[:, 0] - draws[:, 1])[:, AT]}
    if number < FULL:  # every control on six splits, which is enough to see where each lands
        full = X.score_splits(X.Setup(t, S, masks[:6], tuple(range(6)), S2=np.c_[S, np.ones(len(S))]), workers=1)
        out["policies"] = {p: np.mean([s["policies"]["pooled"][p]["router"] for s in full], axis=0)[AT]
                           for p in full[0]["policies"]["pooled"]}
    return out


def worlds() -> list[dict]:
    jobs = [(name, d) for name in WORLDS for d in range(DATASETS)]
    with ProcessPoolExecutor(WORKERS) as pool:
        found = list(pool.map(one_dataset, jobs))
    rows = []
    for i, name in enumerate(WORLDS):
        mine = found[i * DATASETS:(i + 1) * DATASETS]
        for b, budget in enumerate((F.FIRST, F.SECOND)):
            estimate, draws = np.array([m["estimate"][b] for m in mine]), np.array([m["draws"][:, b] for m in mine])
            truth = float(estimate.mean())
            raw = np.percentile(draws, [2.5, 97.5], axis=1)
            low, high = raw + (estimate - draws.mean(1))
            controls = {p: float(np.mean([m["policies"][p][b] for m in mine if "policies" in m]))
                        for p in mine[0]["policies"]}
            rows.append({"world": name, "signal": WORLDS[name], "budget": budget, "mean_gain_over_category": truth,
                         "sd_of_the_estimate": float(estimate.std(ddof=1)),
                         "sd_of_the_resamples": float(draws.std(1, ddof=1).mean()),
                         "shift": float((draws.mean(1) - estimate).mean()),
                         "covers_the_truth": float(((low <= truth) & (truth <= high)).mean()),
                         "claims_a_gain": float((low > 0).mean()),
                         "quality_on_six_splits": controls,
                         "escalation_minus_category_with_probe_paid": controls[X.PRIMARY] - controls[
                             "category_probe"]})
    return rows


def known() -> dict:
    """The two-arm world: the gain against its closed form, and the random control against the line."""
    rows, off_the_line, one = [], 0.0, list(R.WORKLOADS).index("mmlu_pro")
    for seed in range(5):
        t, S = two_arms(seed)
        masks = R.split_masks(t.family)[:10]
        found = np.array([X.primary(t.rows(m), S[m], t.rows(~m), S[~m], (0,)) for m in masks])[:, one]
        rows.append((found[:, 0] - found[:, 2]).mean(0)[AT])  # over the best mix, which is the category router here
        a, held = t.rows(masks[0]), ~masks[0] & (t.family == "mmlu_pro")
        b = t.rows(held)
        Qh, Ch = X.Logistic().fit(S[masks[0]], a.family, a.category, a.Q, a.C).predict(S[held], b.family, b.category)
        _, chosen, _ = X.plans(Qh, Ch, b, (0,), "mmlu_pro")
        random = X.random_points(chosen, b, (0,), "mmlu_pro")
        (c0, q0), (c1, q1) = (b.C[:, 0].mean(), b.Q[:, 0].mean()), (b.C.sum(1).mean(), b.Q[:, 1].mean())
        off_the_line = max(off_the_line, float(np.abs(random[:, 1] - (q0 + (random[:, 0] - c0) / (c1 - c0) * (
            q1 - q0))).max()))
    found = np.mean(rows, axis=0)
    return {"world": TWO, "datasets": 5, "splits": 10,
            "gain": [{"budget": f, "closed_form": known_gain(f), "found": float(found[i])}
                     for i, f in enumerate((F.FIRST, F.SECOND))],
            "random_escalation_largest_distance_from_the_line": off_the_line}


def saving() -> dict:
    """A policy whose plans are the single arms. Its frontier is the best mix, so nothing is gained or saved."""
    t, _ = realistic(0.0, 99)
    single = np.c_[t.C.mean(0), t.Q.mean(0)]
    same = R.summarize(single, single, t.ref, fractions=F.FRACTIONS)
    better = R.summarize(np.r_[single, [[0.25 * single[t.ref, 0], frontier.q_at_cost(frontier.upper_envelope(
        single), 0.5 * single[t.ref, 0])]]], single, t.ref, fractions=F.FRACTIONS)
    return {"router_equals_mix": {"gain": same["gain"], "saving": same["saving"]},
            # One more plan that delivers at a quarter of the cost what the mix delivers at half: the saving is a half.
            "one_plan_at_half_the_price": {"budget": 0.25, "saving": better["saving"][F.FRACTIONS.index(0.25)],
                                           "mix_needs": better["needed"][F.FRACTIONS.index(0.25)]}}


def main() -> None:
    run = Run(__file__, seeds={"datasets": f"0..{DATASETS - 1}", "categories": 7})
    found = {"made_up": True, "datasets_per_world": DATASETS, "resamples": RESAMPLES,
             "splits_per_resample": R.RESAMPLE_SPLITS, "worlds": worlds(), "known": known(), "saving": saving()}
    run.write("live/escalation_check", found)
    for r in found["worlds"]:
        print(f"{r['world']:9s} at {r['budget']:.0%}: gain over the category router "
              f"{100 * r['mean_gain_over_category']:+.2f} points, interval covers it in {r['covers_the_truth']:.0%}, "
              f"claims a gain in {r['claims_a_gain']:.0%}")
    for g in found["known"]["gain"]:
        print(f"known     at {g['budget']:.0%}: closed form {100 * g['closed_form']:.2f}, found {100 * g['found']:.2f}")
    print("random escalation, largest distance from the line:",
          found["known"]["random_escalation_largest_distance_from_the_line"])
    print("saving when the router is the mix:", found["saving"]["router_equals_mix"]["saving"])


if __name__ == "__main__":
    main()
