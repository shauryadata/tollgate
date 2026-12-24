"""The answers of both gates as tables, and what can be said about each arm before any routing.

Reads only files that are in git. An arm's first answer to a task is sample 0, its second one is sample 1.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.live.bank import load_manifest
from tollgate.live.config import FLAGS_FILE, LIVE_RESULTS, MMLU_IN_USE, load_config
from tollgate.live.flags import FROM_ANSWERS
from tollgate.live.report import share, wilson
from tollgate.live.routing import FAMILY_SIZE, WORKLOADS, Table, of_workload, stack, weights

CLAUDE5 = ("haiku-med", "haiku-high", "sonnet-low", "sonnet-med", "opus-xhigh")
CLAUDE3 = ("haiku-med", "sonnet-med", "opus-xhigh")  # one arm per model, chosen before the evaluation answers
RETIRED = ("haiku-off", "haiku-low")  # left the menu on Dec 23, because they were refused too often
BANK5 = ("deepseek-v4-flash", "deepseek-v4-pro", "glm-5-3-flash", "glm-5.3", "kimi-k2.7-code")
MENUS = {"claude5": (CLAUDE5, "opus-xhigh"), "claude3": (CLAUDE3, "opus-xhigh"), "bank5": (BANK5, "deepseek-v4-pro"),
         "all10": (CLAUDE5 + BANK5, "opus-xhigh")}
# The bank's models answered the bank's MMLU-Pro prompt and Claude answers ours, so the two meet on coding only.
ONLY_ON = {"all10": ("livecodebench",)}
STEPS = (("haiku-med", "haiku-high"), ("sonnet-low", "sonnet-med"))  # one model, less effort and more
RUNS = ("p1", "p2", "b0", "b1", "c0", "c1", "c2")  # the others ask some of the same tasks a third time
WORDING = {"mmlu_pro": "answer_only", "livecodebench": "bank"}  # the prompt whose answers count in each family
Z = 1.959963984540054


def workloads(menu: str) -> tuple[str, ...]:
    return ONLY_ON.get(menu, tuple(WORKLOADS))


def load_scores(folder: Path = LIVE_RESULTS, gates: tuple[str, ...] = ("2A", "2B")) -> pd.DataFrame:
    """Every answer of these gates, to either wording and from every arm.

    Gate 2C wrote its answers under Gate 2B's in the same file. They are left out unless they are asked for, so that
    no table of Gate 2B can change.
    """
    scores = pd.concat([pd.read_csv(folder / f"{name}.csv") for name in ("pilot_scores", "eval_scores")],
                       ignore_index=True)
    runs = {r.id for r in load_config().runs.values() if r.gate in gates}
    return scores[scores["run"].isin(runs)].reset_index(drop=True)


def load_answers(folder: Path = LIVE_RESULTS, runs: tuple[str, ...] = RUNS, arms: tuple[str, ...] = CLAUDE5,
                 gates: tuple[str, ...] = ("2A", "2B")) -> pd.DataFrame:
    """One row per arm of the menu, task, and sample, with the task's place in the manifest.

    An answer to another wording is another experiment, so it is left out here. The side tables read `load_scores`.
    """
    scores = load_scores(folder, gates)
    scores = scores[scores["run"].isin(runs) & scores["arm"].isin(arms)
                    & (scores["prompt"] == scores["family"].map(WORDING))]
    a = scores.merge(load_manifest()[["task_id", "split", "subset", "task_index"]], on="task_id",
                     validate="many_to_one")
    if a.duplicated(["task_id", "arm", "sample_index"]).any():
        raise ValueError("an arm has two answers for one sample of a task")
    return a.assign(category=a["family"] + ":" + a["subset"], answered=a["status"] == "succeeded")


def load_flags(file: Path = FLAGS_FILE) -> tuple[set[str], set[str]]:
    """Tasks flagged from their own text, and the ones that Gate 2A found by looking at answers."""
    flags = pd.read_csv(file)
    seen = flags["flag"] == FROM_ANSWERS
    return set(flags.loc[~seen, "task_id"]), set(flags.loc[seen, "task_id"])


def tasks_of(split: str) -> pd.DataFrame:
    """The tasks of a split that this gate uses, in the fixed order."""
    m = load_manifest()
    m = m[(m["split"] == split) & ((m["family"] != "mmlu_pro") | (m["order"] < MMLU_IN_USE))]
    return m.assign(category=m["family"] + ":" + m["subset"])


def table(answers: pd.DataFrame, bank: pd.DataFrame, split: str, *, sample: int = 0, grade: str = "quality_ours",
          without: set[str] | None = None) -> tuple[Table, pd.DataFrame, list[str]]:
    """All ten options on every task of a split that all five Claude arms have answered.

    Also returns the tasks in the table and the ones left out. Every menu takes its columns from here, so all menus
    are compared on the same tasks.
    """
    mine = answers[(answers["split"] == split) & (answers["sample_index"] == sample) & answers["answered"]]
    asked = tasks_of(split)
    asked = asked[asked["task_id"].isin(answers.loc[(answers["split"] == split) & (answers["sample_index"] == sample),
                                                    "task_id"]) & ~asked["task_id"].isin(without or set())]
    order = asked["task_id"].to_numpy()
    of_bank = bank[bank["task_id"].isin(order)]
    parts = [(mine.pivot(index="task_id", columns="arm", values=v), of_bank.pivot(
        index="task_id", columns="model_id", values=b)) for v, b in (("quality", grade), ("list_cost_usd", "cost_usd"))]
    Q, C = (np.hstack([a.reindex(index=order, columns=CLAUDE5).to_numpy(float),
                       b.reindex(index=order, columns=BANK5).to_numpy(float)]) for a, b in parts)
    whole = np.isfinite(Q).all(1) & np.isfinite(C).all(1)
    kept = asked[whole]
    names = CLAUDE5 + BANK5
    return (Table(names, names.index("opus-xhigh"), Q[whole], C[whole], kept["family"].to_numpy(str),
                  kept["category"].to_numpy(str)), kept, order[~whole].tolist())


def two_answers(answers: pd.DataFrame, bank: pd.DataFrame) -> tuple[Table, Table, dict[str, int]]:
    """First and second answers of the Claude arms, on every task of both splits that all five answered twice."""
    parts, counts = [], {}
    for split in ("cal", "eval"):
        (first, a, _), (second, b, _) = (table(answers, bank, split, sample=s) for s in (0, 1))
        twice = set(a["task_id"]) & set(b["task_id"])
        parts.append([t.rows(kept["task_id"].isin(twice).to_numpy()) for t, kept in ((first, a), (second, b))])
        counts[split] = len(twice)
    first, second = (stack(x, y).menu(CLAUDE5, "opus-xhigh") for x, y in zip(*parts, strict=True))
    return first, second, counts


# One arm at a time


def weighted_share(hits: np.ndarray, w: np.ndarray) -> dict:
    """A share and its Wilson interval. With unequal weights the sample counts as fewer tasks, (sum w)^2 / sum w^2."""
    n = w.sum() ** 2 / (w**2).sum()
    p = float((hits * w).sum() / w.sum())
    low, high = wilson(p * n, n)
    return {"share": p, "low": low, "high": high, "tasks": len(hits), "effective_tasks": float(n)}


def single_arms(t: Table, kept: pd.DataFrame, answers: pd.DataFrame) -> list[dict]:
    first = answers[(answers["split"] == "eval") & (answers["sample_index"] == 0)].set_index(["arm", "task_id"])
    out = []
    for workload in WORKLOADS:
        keep = of_workload(t.family, workload)
        rows, ids = t.rows(keep), kept["task_id"].to_numpy()[keep]
        w = weights(rows.family, workload)
        cost = (rows.C * w[:, None]).mean(0)
        for j, name in enumerate(t.names):
            row = {"workload": workload, "option": name, "quality": weighted_share(rows.Q[:, j], w),
                   "cost_usd": float(cost[j]), "cost_share_of_reference": float(cost[j] / cost[t.ref])}
            if name in CLAUDE5:
                outcome = first.loc[name].loc[ids, "outcome"].to_numpy()
                row |= {k: weighted_share((outcome == v).astype(float), w) for k, v in (
                    ("cut_off", "truncated"), ("refused", "refused"), ("unreadable", "unparsed"))}
            out.append(row)
    return out


def paired(a: np.ndarray, b: np.ndarray) -> dict:
    """The mean of b - a over the same tasks, with the 95% interval of a mean of paired differences."""
    d = b - a
    half = Z * d.std(ddof=1) / np.sqrt(len(d))
    return {"difference": float(d.mean()), "low": float(d.mean() - half), "high": float(d.mean() + half),
            "better": int((d > 0).sum()), "worse": int((d < 0).sum()), "tasks": len(d)}


def effort_steps(t: Table, kept: pd.DataFrame, answers: pd.DataFrame) -> list[dict]:
    """What more effort changes inside one model, on the same tasks."""
    first = answers[(answers["split"] == "eval") & (answers["sample_index"] == 0)].set_index(["arm", "task_id"])
    out = []
    for family in FAMILY_SIZE:
        keep = t.family == family
        rows, ids = t.rows(keep), kept["task_id"].to_numpy()[keep]
        for less, more in STEPS:
            i, j = t.names.index(less), t.names.index(more)
            row = {"family": family, "from": less, "to": more, "quality": paired(rows.Q[:, i], rows.Q[:, j]),
                   "cost_ratio": float(rows.C[:, j].mean() / rows.C[:, i].mean())}
            for label, arm in (("from", less), ("to", more)):
                mine = first.loc[arm].loc[ids]
                row |= {f"{label}_thought": share(int((mine["thinking_tokens"] > 0).sum()), len(mine)),
                        f"{label}_cut_off": share(int((mine["outcome"] == "truncated").sum()), len(mine))}
            out.append(row)
    return out


def noise(answers: pd.DataFrame, arms: tuple[str, ...] = CLAUDE5) -> list[dict]:
    """How often the same arm, asked the same task twice, moves between right and wrong."""
    done = answers[answers["answered"]]
    two = done[done["sample_index"] == 0].merge(done[done["sample_index"] == 1], on=["arm", "family", "task_id"],
                                                suffixes=("_0", "_1"), validate="one_to_one")
    out = []
    for family in FAMILY_SIZE:
        for arm in arms:
            mine = two[(two["arm"] == arm) & (two["family"] == family)]
            if len(mine):
                out.append({"arm": arm, "family": family, "tasks": len(mine),
                            "changed": share(int((mine["quality_0"] != mine["quality_1"]).sum()), len(mine)),
                            "quality_first": float(mine["quality_0"].mean()),
                            "quality_second": float(mine["quality_1"].mean())})
    return out


def by_category(t: Table, arms: tuple[str, ...] = CLAUDE5) -> list[dict]:
    """Quality and cost of every Claude arm in each group that the category router sees."""
    out, levels = [], {"easy": 0, "medium": 1, "hard": 2}
    for category in dict.fromkeys(sorted(t.category, key=lambda c: (
            c.split(":")[0] != "mmlu_pro", levels.get(c.split(":")[1], 0), c))):
        rows = t.rows(t.category == category)
        out += [{"category": category, "tasks": len(rows.Q), "arm": arm, "quality": share(int(q), len(rows.Q)),
                 "cost_usd": float(c)} for arm, q, c in zip(t.names, rows.Q.sum(0), rows.C.mean(0), strict=True)
                if arm in arms]
    return out


# What the refusals of Dec 23 changed. None of this enters a router, a mix, or an oracle.

REFUSAL_GROUPS = (("MMLU-Pro, the bank's prompt, Dec 22", "mmlu_pro", ("p1", "p2")),
                  ("MMLU-Pro, the bank's prompt, Dec 23, calibration", "mmlu_pro", ("b0",)),
                  ("MMLU-Pro, the bank's prompt, Dec 23, block 1", "mmlu_pro", ("b1",)),
                  ("MMLU-Pro, the answer-only prompt", "mmlu_pro", ("cprobe", "c0", "c1", "c2")),
                  ("LiveCodeBench, Dec 22", "livecodebench", ("p1",)),
                  ("LiveCodeBench, from Dec 23 on", "livecodebench", ("b0", "b1", "cprobe", "c0", "c1", "c2")))


def refusals(scores: pd.DataFrame) -> list[dict]:
    """How often each arm was refused, before and after the change of prompt."""
    out = []
    for group, family, runs in REFUSAL_GROUPS:
        mine = scores[(scores["family"] == family) & scores["run"].isin(runs) & (scores["status"] == "succeeded")]
        out += [{"group": group, "arm": arm, "refused": share(int((g["outcome"] == "refused").sum()), len(g))}
                for arm in (*RETIRED, *CLAUDE5) if len(g := mine[mine["arm"] == arm])]
    return out


def refused_without_thinking(scores: pd.DataFrame) -> list[dict]:
    """Coding answers that were refused, apart for answers with and without thinking.

    An arm that skips thinking works the problem out in its answer, and that is what the safeguard looks for.
    """
    mine, out = scores[(scores["family"] == "livecodebench") & (scores["status"] == "succeeded")], []
    for arm in (*RETIRED, *CLAUDE5):
        rows = mine[mine["arm"] == arm]
        thought = rows["thinking_tokens"] > 0
        out.append({"arm": arm, **{name: share(int((g["outcome"] == "refused").sum()), len(g)) for name, g in (
            ("without_thinking", rows[~thought]), ("with_thinking", rows[thought]))}})
    return out


def under(rows: pd.DataFrame) -> dict:
    """What an arm did under one prompt, as means over its answers."""
    return {"answers": len(rows), "quality": float(rows["quality"].mean()),
            "list_cost_usd": float(rows["list_cost_usd"].mean()), "input_tokens": float(rows["input_tokens"].mean()),
            "thinking_tokens": float(rows["thinking_tokens"].mean()),
            "visible_tokens": float((rows["output_tokens"] - rows["thinking_tokens"]).mean()),
            "thought": share(int((rows["thinking_tokens"] > 0).sum()), len(rows)),
            "refused": int((rows["outcome"] == "refused").sum()),
            "cut_off": int((rows["outcome"] == "truncated").sum())}


def prompts_compared(scores: pd.DataFrame) -> list[dict]:
    """The same calibration questions under both prompts, for the arms that answered both.

    Every question was asked twice under each prompt. It counts with the mean of its answers, so the pairs are questions
    and not answers.
    """
    asked = tasks_of("cal")
    asked = asked.loc[asked["family"] == "mmlu_pro", "task_id"]
    rows = scores[scores["task_id"].isin(asked) & scores["run"].isin(("p1", "p2", "b0", "c0"))
                  & (scores["status"] == "succeeded")]
    out = []
    for arm in CLAUDE5:
        parts = [rows[(rows["arm"] == arm) & (rows["prompt"] == p)] for p in ("bank", "answer_only")]
        both = set(parts[0]["task_id"]) & set(parts[1]["task_id"])
        if both:
            old, new = (p[p["task_id"].isin(both)] for p in parts)
            a, b = (p.groupby("task_id")["quality"].mean() for p in (old, new))
            out.append({"arm": arm, "tasks": len(both), "bank": under(old), "answer_only": under(new),
                        "quality": paired(a.to_numpy(float), b.loc[a.index].to_numpy(float)),
                        "cost_ratio": float(new["list_cost_usd"].mean() / old["list_cost_usd"].mean())})
    return out


def retired_arms(scores: pd.DataFrame) -> list[dict]:
    """What the arms that left the menu scored, and how often they were refused. A refusal counts as wrong."""
    out = []
    for arm, run in ((a, r) for a in RETIRED for r in ("p1", "p2", "b1", "c0")):
        for family in FAMILY_SIZE:
            mine = scores[(scores["arm"] == arm) & (scores["run"] == run) & (scores["family"] == family)]
            if len(mine):
                answered = mine[mine["outcome"] != "refused"]
                out.append({"arm": arm, "run": run, "family": family, "tasks": len(mine),
                            "quality": share(int(mine["quality"].sum()), len(mine)),
                            "quality_when_answered": share(int(answered["quality"].sum()), len(answered)),
                            "refused": share(len(mine) - len(answered), len(mine)),
                            "cut_off": share(int((mine["outcome"] == "truncated").sum()), len(mine)),
                            "list_cost_usd": float(mine["list_cost_usd"].mean())})
    return out


def token_limit(first: pd.DataFrame, again: pd.DataFrame, planned: dict[str, int]) -> list[dict]:
    """What the token limit took: how many cut-off answers are right with more room.

    `first` holds the main run and `again` the same questions with the larger limit. `planned` is the number of tasks
    per family. The gain in quality counts a right answer as one task.
    """
    out = []
    for arm in CLAUDE5:
        for family, tasks in planned.items():
            cut = first[(first["arm"] == arm) & (first["family"] == family) & (first["outcome"] == "truncated")]
            mine = again[(again["arm"] == arm) & again["task_id"].isin(cut["task_id"])]
            right = int(mine["quality"].sum())
            out.append({"arm": arm, "family": family, "tasks": tasks, "cut_off": len(cut), "asked_again": len(mine),
                        "right_with_more_room": right, "still_cut_off": int((mine["outcome"] == "truncated").sum()),
                        "quality_it_would_add": right / tasks,
                        "output_tokens_mean": float(mine["output_tokens"].mean()) if len(mine) else None,
                        "list_cost_usd": float(mine["list_cost_usd"].sum())})
    return out


def price_of_the_rest(spend: pd.DataFrame, bought: int, run: str = "c1", family: str = "mmlu_pro") -> dict:
    """What the bank's other tasks of a family would cost on the same arms, at the mean price paid in this run."""
    paid = float(spend.loc[(spend["run"] == run) & (spend["family"] == family), "billed_usd"].sum())
    left = FAMILY_SIZE[family] - bought
    return {"family": family, "tasks_bought": bought, "tasks_left": left, "billed_usd": paid,
            "usd_for_the_rest": paid / bought * left}
