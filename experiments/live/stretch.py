"""Two small extras of Gate 2B: a router that reads the question, and a cap on the mean time per answer.

Neither is part of the analysis plan, and neither can change the headline.
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from tollgate.data.splits import BANK_SEEDS, validation_mask
from tollgate.evaluate import frontier
from tollgate.live import routing as R
from tollgate.live.prompts import question_of
from tollgate.live.routing import FRACTIONS, Table
from tollgate.predict.ridge import TextRidge

TEXT_ROUTERS = {"text": False, "text and category": True}  # whether the category is a feature too


# A router that reads the question


def common_start(texts: list[str]) -> int:
    """How many characters all texts share at the start, cut back to the end of a line."""
    shared = os.path.commonprefix(texts)
    return shared.rfind("\n") + 1


def questions_alone(prompts: list[str], family: np.ndarray) -> list[str]:
    """The question of each task without what every prompt of its family says.

    `prompts` are the bank's. Of an MMLU-Pro prompt only the question with its options is left, which is also all that
    Claude was shown. Of a coding prompt the part that all of them share at the start is cut off.
    """
    code = [p for p, f in zip(prompts, family, strict=True) if f != "mmlu_pro"]
    start = common_start(code)
    return [question_of(p) if f == "mmlu_pro" else p[start:] for p, f in zip(prompts, family, strict=True)]


@dataclass(frozen=True)
class TextJobs:
    table: Table
    texts: np.ndarray
    masks: np.ndarray
    seeds: tuple[int, ...]
    workload: str = "pooled"

    def score(self, k: int) -> dict[str, dict]:
        """Every router on one split. The text routers choose their penalties inside the fitted tasks."""
        t, fit, shared, out = self.table, self.masks[k], {}, {}
        a, b = t.rows(fit), t.rows(~fit)
        w = R.weights(b.family, self.workload)[:, None]
        single = np.c_[(b.C * w).mean(0), (b.Q * w).mean(0)]
        for name, use_category in TEXT_ROUTERS.items():
            m = TextRidge(use_category).fit(self.texts[fit], a.category, a.Q, a.C,
                                            validation_mask(a.category, self.seeds[k]), shared)
            Qh, Ch = m.predict(self.texts[~fit], b.category)
            points = frontier.points(frontier.assignments(Qh * w, Ch * w, b.ref), b.Q * w, b.C * w)
            out[name] = R.summarize(points, single, b.ref)
        out["category"] = R.score_policy("category", a, b, self.workload)
        return out


_jobs: TextJobs | None = None


def _start(jobs: TextJobs) -> None:
    global _jobs
    _jobs = jobs


def _score(k: int) -> dict:
    return _jobs.score(k)


def text_routers(t: Table, texts: list[str], fractions=(0.25, 0.50), workers: int = 5) -> list[dict]:
    """The gain over the best mix on the 60 splits, and how much better or worse than the category router it is."""
    jobs = TextJobs(t, np.array(texts, dtype=object), R.split_masks(t.family), tuple(BANK_SEEDS))
    if workers == 1:
        found = [jobs.score(k) for k in range(len(jobs.masks))]
    else:
        with ProcessPoolExecutor(workers, initializer=_start, initargs=(jobs,)) as pool:
            found = list(pool.map(_score, range(len(jobs.masks)), chunksize=4))
    rows = []
    for name in (*TEXT_ROUTERS, "category"):
        for f in fractions:
            b = FRACTIONS.index(f)
            gain, router, other = (np.array([r[n][k][b] for r in found], float) for n, k in (
                (name, "gain"), (name, "router"), ("category", "router")))
            rows.append({"router": name, "budget": f, "gain": spread(gain), "over_category": spread(router - other)})
    return rows


def spread(v: np.ndarray) -> dict:
    return {"mean": float(v.mean()), "sd": float(v.std(ddof=1)), "p5": float(np.percentile(v, 5)),
            "p95": float(np.percentile(v, 95)), "splits": len(v)}


# A cap on the mean time per answer


def speeds(probe: pd.DataFrame, model: dict[str, str]) -> pd.DataFrame:
    """Two numbers per model from the pilot's latency probe: seconds before anything is written, and tokens per second.

    Thinking comes before the first visible text, so only answers without thinking show the first number. Effort
    changes how many tokens a model writes and not how fast it writes them, so the arms of one model share a row. That
    also covers the two arms that joined after the probe.
    """
    rows = {}
    for arm, mine in probe.groupby(probe["arm"].map(model)):
        start = float(mine.loc[mine["thinking_tokens"].fillna(0) == 0, "first_text_seconds"].median())
        rows[arm] = {"start_seconds": start, "tokens_per_second": float(
            (mine["output_tokens"] / (mine["total_seconds"] - start)).median()), "requests": len(mine)}
        guess = start + mine["output_tokens"] / rows[arm]["tokens_per_second"]
        rows[arm]["median_error"] = float(((guess - mine["total_seconds"]).abs() / mine["total_seconds"]).median())
    return pd.DataFrame(rows).T


def best_plan(Q: np.ndarray, C: np.ndarray, T: np.ndarray, w: np.ndarray, budget: float,
              cap: float | None) -> np.ndarray | None:
    """Shares x[group, arm] that maximize quality under a budget on the mean cost and, if given, on the mean time.

    `w` is each group's share of the workload. None means that no plan keeps to both limits.
    """
    groups, arms = Q.shape
    limits = [(C, budget)] + ([] if cap is None else [(T, cap)])
    A = np.array([(M * w[:, None]).ravel() for M, _ in limits])
    one = np.kron(np.eye(groups), np.ones(arms))
    s = linprog(-(Q * w[:, None]).ravel(), A_ub=A, b_ub=[b for _, b in limits], A_eq=one, b_eq=np.ones(groups),
                bounds=(0, 1), method="highs")
    if s.status == 2:
        return None
    if not s.success:
        raise RuntimeError(s.message)
    return s.x.reshape(groups, arms)


def latency_frontier(t: Table, T: np.ndarray, shares_of_reference=(None, 0.75, 0.50), workload: str = "pooled",
                     fractions=FRACTIONS) -> list[dict]:
    """The category router's plan at each budget, with and without a cap on the mean time, on the 60 splits.

    Budgets and caps are shares of the reference's mean cost and mean time on the fitted tasks.
    """
    keep = R.of_workload(t.family, workload)
    t, T = t.rows(keep), T[keep]
    names, codes = np.unique(t.category, return_inverse=True)
    out = {(f, s): [] for f in fractions for s in shares_of_reference}
    for mask in R.split_masks(t.family):
        fitted, scored = ([_means(M[side], codes[side], len(names)) for M in (t.Q, t.C, T)] for side in (mask, ~mask))
        w = np.bincount(codes[~mask], weights=R.weights(t.family[~mask], workload), minlength=len(names))
        w = w / w.sum()
        cost, time = (float((M[:, t.ref] * w).sum()) for M in fitted[1:])
        for f, s in out:
            x = best_plan(*fitted, w, f * cost, None if s is None else s * time)
            out[f, s].append(None if x is None else [float((M * x * w[:, None]).sum()) for M in scored])
    rows = []
    for (f, s), found in out.items():
        row = {"budget": f, "time_cap_share": s, "feasible": all(v is not None for v in found)}
        if row["feasible"]:
            quality, cost, seconds = np.mean(found, axis=0)
            row |= {"quality": float(quality), "cost_usd": float(cost), "seconds": float(seconds)}
        rows.append(row)
    return rows


def _means(M: np.ndarray, codes: np.ndarray, groups: int) -> np.ndarray:
    n = np.bincount(codes, minlength=groups)
    if (n == 0).any():
        raise ValueError("a category has no fitted task")
    return np.stack([np.bincount(codes, weights=M[:, j], minlength=groups) for j in range(M.shape[1])], axis=1) / n[
        :, None]


# The experiment


def task_seconds(answers: pd.DataFrame, kept: pd.DataFrame, names: tuple[str, ...], speed: pd.DataFrame,
                 model: dict[str, str]) -> np.ndarray:
    """Seconds per task and arm, from each answer's own output tokens and its model's two measured numbers."""
    first = answers[(answers["split"] == "eval") & (answers["sample_index"] == 0)]
    out = first.pivot_table(index="task_id", columns="arm", values="output_tokens").loc[kept["task_id"], list(names)]
    start = np.array([speed.at[model[a], "start_seconds"] for a in names])
    rate = np.array([speed.at[model[a], "tokens_per_second"] for a in names])
    return start + out.to_numpy(float) / rate


def main() -> None:
    from tollgate.live.bank import load_bank
    from tollgate.live.config import LIVE_RESULTS, load_config
    from tollgate.live.evaluation import MENUS, load_answers, table
    from tollgate.results import Run

    run, config = Run(__file__, seeds={"splits": "0..59"}), load_config()
    answers = load_answers(LIVE_RESULTS)
    ev, kept, _ = table(answers, pd.read_csv(LIVE_RESULTS / "bank_scores.csv"), "eval")
    names, reference = MENUS["claude5"]
    menu = ev.menu(names, reference)

    prompts = load_bank("tasks").set_index("task_id")["prompt"]
    texts = questions_alone([prompts[t] for t in kept["task_id"]], ev.family)
    routers = text_routers(menu, texts)

    probe = pd.read_csv(LIVE_RESULTS / "pilot_scores.csv")
    model = {a: config.arms[a].model for a in names}
    speed = speeds(probe[probe["total_seconds"].notna() & probe["first_text_seconds"].notna()], model)
    T = task_seconds(answers, kept, names, speed, model)
    capped = latency_frontier(menu, T)
    run.write("live/stretch", {
        "tasks": len(menu.Q), "arms": list(names), "reference": reference,
        "text_router": {"shortest_question": min(len(x) for x in texts), "longest_question": max(len(x) for x in texts),
                        "rows": routers},
        "latency": {"model": speed.reset_index(names="model").to_dict("records"),
                    "seconds_per_task": {a: float(T[:, i].mean()) for i, a in enumerate(names)}, "rows": capped}})
    for r in routers:
        print(r["router"], r["budget"], f"gain {100 * r['gain']['mean']:+.2f}",
              f"over the category router {100 * r['over_category']['mean']:+.2f}")
    for r in capped:
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
