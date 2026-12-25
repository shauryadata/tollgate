"""Gate 2C, parts A and B, on made-up answers: the saving at equal quality, an arm against another, the menus."""

import numpy as np
import pandas as pd
import pytest

from tollgate.live import effort as F
from tollgate.live import evaluation as E
from tollgate.live import routing as R
from tollgate.live.routing import Table

QUARTER = F.FRACTIONS.index(0.25)


def wide(n_mmlu=150, n_code=90, seed=0):
    """Seven arms with the wide menu's names. Dearer arms are right more often, and categories differ."""
    rng = np.random.default_rng(seed)
    family = np.array(["mmlu_pro"] * n_mmlu + ["livecodebench"] * n_code)
    kind = rng.integers(4, size=len(family))
    strength = np.clip(np.linspace(0.55, 0.9, 7) + rng.uniform(-0.25, 0.1, (2, 4, 7)), 0.05, 0.98)
    Q = (rng.random((len(family), 7)) < strength[(family == "livecodebench").astype(int), kind]).astype(float)
    C = np.array([1, 2, 6, 8, 9, 13, 20.0]) * rng.lognormal(0, 0.3, (len(family), 7)) / 1000
    return Table(F.WIDE, F.WIDE.index(F.REF), Q, C, family, np.char.add(family, np.char.mod(":%d", kind)))


# The saving at equal quality


def test_a_router_that_is_the_best_mix_saves_nothing():
    single = np.array([[1.0, 0.5], [4.0, 0.8], [10.0, 0.9]])
    found = R.summarize(single, single, 2, fractions=F.FRACTIONS)
    assert found["gain"] == pytest.approx([0] * 5) and found["saving"] == pytest.approx([0] * 5, abs=1e-12)
    assert found["mix_reaches"] == [True] * 5 and found["needed"] == pytest.approx(F.FRACTIONS)


def test_a_plan_at_half_the_price_is_a_saving_of_a_half():
    single = np.array([[1.0, 0.5], [10.0, 0.9]])
    at_half = 0.5 + (5 - 1) / 9 * 0.4  # what the mix delivers at half the reference's cost
    found = R.summarize(np.r_[single, [[2.5, at_half]]], single, 1, fractions=F.FRACTIONS)
    assert found["saving"][QUARTER] == pytest.approx(0.5) and found["needed"][QUARTER] == pytest.approx(0.5)
    # At the full budget the router's frontier has ended where the mix's ends. Nothing is saved there.
    assert found["saving"][-1] == pytest.approx(0, abs=1e-12)


def test_a_quality_the_mix_never_reaches_is_recorded_and_not_averaged():
    single = np.array([[1.0, 0.5], [10.0, 0.9]])
    found = R.summarize(np.r_[single, [[2.5, 0.95]]], single, 1, fractions=F.FRACTIONS)
    assert found["mix_reaches"][QUARTER] is False and np.isnan(found["saving"][QUARTER])
    assert found["mix_reaches"][0] is True  # at 10% the router is still the cheap arm
    rows = [{"saving": [0.2, np.nan], "needed": [0.4, np.nan]}, {"saving": [0.4, np.nan], "needed": [0.6, 0.9]}]
    means = R.mean_of_splits(rows, ("saving", "needed"))
    assert means[0, 0] == pytest.approx(0.3) and np.isnan(means[0, 1]) and means[1, 1] == pytest.approx(0.9)


def test_a_budget_below_the_cheapest_plan_has_no_saving():
    single = np.array([[2.0, 0.5], [10.0, 0.9]])
    found = R.summarize(single, single, 1, fractions=F.FRACTIONS)
    assert found["router"][0] is None and np.isnan(found["saving"][0]) and found["mix_reaches"][0] is None


# One arm against another


def test_an_arm_is_compared_on_the_same_tasks_with_the_families_weighed():
    n = 40
    family = np.array(["mmlu_pro"] * 30 + ["livecodebench"] * 10)
    Q = np.c_[np.ones(n), np.r_[np.ones(30), np.zeros(10)]]  # the second arm misses every coding task
    t = Table(("opus-xhigh", "opus-med"), 0, Q, np.tile([4.0, 3.0], (n, 1)), family, family)
    found = {r["workload"]: r for r in F.against_reference(t, resamples=50)}
    assert found["mmlu_pro"]["difference"] == 0 and found["livecodebench"]["difference"] == -1
    assert found["pooled"]["difference"] == pytest.approx(-967 / 12871)
    assert found["pooled"]["cost_ratio"] == pytest.approx(0.75) and found["pooled"]["worse"] == 10
    assert found["mmlu_pro"]["interval_above_minus_margin"] and not found["mmlu_pro"]["interval_excludes_zero"]
    assert found["livecodebench"]["interval_excludes_zero"] and not found["pooled"]["interval_above_minus_margin"]
    assert found["pooled"]["usd_per_extra_right_answer"] is None  # the step buys no right answer


def test_an_effort_step_has_the_price_of_one_more_right_answer():
    t = wide()
    steps = {(r["from"], r["to"], r["workload"]): r for r in F.effort_steps(t, resamples=20)}
    assert len(steps) == len(F.STEPS) * 3
    step = steps["opus-med", "opus-xhigh", "mmlu_pro"]
    rows = t.family == "mmlu_pro"
    i, j = F.WIDE.index("opus-med"), F.WIDE.index("opus-xhigh")
    gain = t.Q[rows, j].mean() - t.Q[rows, i].mean()
    assert step["difference"] == pytest.approx(gain)
    assert step["usd_per_extra_right_answer"] == pytest.approx((t.C[rows, j].mean() - t.C[rows, i].mean()) / gain)
    assert step["interval"]["low"] < step["difference"] < step["interval"]["high"]


# The two menus


def test_more_arms_never_lower_the_best_mix_and_claude5_is_not_touched():
    t = wide()
    found = F.frontiers(t, F.menus(), resamples=4, workers=1)
    alone = F.frontiers(t.menu(*F.menus()["claude5"]), {"claude5": F.menus()["claude5"]}, resamples=4, workers=1)
    rows = {(r["workload"], r["menu"], r["router"], r["budget"]): r for r in found["rows"]}
    for r in alone["rows"]:  # the narrow menu gives the same numbers with and without the wide one beside it
        mine = rows[r["workload"], "claude5", r["router"], r["budget"]]
        assert mine["feasible"] == r["feasible"]
        if r["feasible"]:
            assert (mine["quality"], mine["mix"]) == pytest.approx((r["quality"], r["mix"]))
            assert mine.get("saving") == pytest.approx(r.get("saving"))
    added = F.menu_difference(found)
    assert len(added) == 3 * len(F.FRACTIONS)
    assert all(r["mix_difference"] >= -1e-12 for r in added if "mix_difference" in r)
    assert any(r["mix_difference"] > 0 for r in added)  # here a cheaper Opus arm lifts the mix somewhere
    assert all(r["mix_interval"]["low"] <= r["mix_difference"] <= r["mix_interval"]["high"] for r in added)
    assert found["largest_path_difference"] < 1e-9
    assert F.same_as_gate_2b(found, [{**r, "protocol": "60_splits"} for r in found["rows"]]) == 0


def test_a_refused_answer_without_a_count_of_thinking_tokens_does_not_void_the_mean():
    """The API reports no thinking tokens for an answer it refused. Seen in Gate 2C: two of 4,000 answers."""
    t = wide(n_mmlu=6, n_code=4)
    ids = [f"t{i}" for i in range(len(t.family))]
    kept = pd.DataFrame({"task_id": ids, "family": t.family})
    answers = pd.DataFrame([{"split": "eval", "sample_index": 0, "arm": arm, "task_id": i, "billed_cost_usd": 0.001,
                             "input_tokens": 300.0, "output_tokens": 50.0, "thinking_tokens": 40.0,
                             "outcome": "correct"} for arm in t.names for i in ids])
    refused = (answers["arm"] == "opus-low") & (answers["task_id"] == "t0")
    answers.loc[refused, "thinking_tokens"], answers.loc[refused, "outcome"] = np.nan, "refused"
    rows = {(r["workload"], r["arm"]): r for r in F.arms_table(t, kept, answers)}
    for workload in ("mmlu_pro", "pooled"):
        assert rows[workload, "opus-low"]["thinking_tokens"] == pytest.approx(40.0)
    assert rows["mmlu_pro", "opus-low"]["refused"]["share"] == pytest.approx(1 / 6)
    assert rows["mmlu_pro", "opus-low"]["thought"]["share"] == pytest.approx(5 / 6)
    assert rows["mmlu_pro", "opus-med"]["thought"]["share"] == 1


def test_an_arm_that_did_not_finish_leaves_the_wide_menu():
    rows = pd.DataFrame([{"run": "d1", "sample_index": 0, "arm": arm, "family": f, "task_id": f"{f}:{i}"}
                         for arm in F.NEW_ARMS for f, n in (("mmlu_pro", 4), ("livecodebench", 3)) for i in range(n)])
    planned = {"mmlu_pro": 4, "livecodebench": 3}
    assert F.finished(rows, planned) == {"opus-low": True, "opus-med": True}
    short = rows[~((rows["arm"] == "opus-low") & (rows["task_id"] == "livecodebench:2"))]
    done = F.finished(short, planned)
    assert done == {"opus-low": False, "opus-med": True}
    arms = tuple(a for a in F.WIDE if done.get(a, True))
    assert F.menus(arms)["wide"][0] == tuple(a for a in F.WIDE if a != "opus-low")
    assert F.menus(arms)["claude5"] == (E.CLAUDE5, "opus-xhigh")


# The rows of Gate 2C stay out of Gate 2B's tables


def test_gate_2b_never_reads_a_row_of_gate_2c(tmp_path, monkeypatch):
    m = pd.DataFrame({"task_id": ["m:1", "m:2", "c:1"], "family": ["mmlu_pro", "mmlu_pro", "livecodebench"],
                      "subset": ["law", "math", "easy"], "split": "eval", "order": [0, 1, 0], "task_index": range(3)})
    monkeypatch.setattr(E, "load_manifest", lambda: m)

    def rows(arms, run):
        return pd.DataFrame([{"task_id": t, "family": f, "arm": arm, "run": run, "sample_index": 0, "quality": 1,
                              "prompt": "answer_only" if f == "mmlu_pro" else "bank", "outcome": "correct",
                              "status": "succeeded", "thinking_tokens": 10, "list_cost_usd": 0.001 * (j + 1),
                              "output_tokens": 100} for t, f in zip(m["task_id"], m["family"], strict=True)
                             for j, arm in enumerate(arms)])

    old, new = rows(E.CLAUDE5, "c1"), rows(F.NEW_ARMS, "d1")
    old.head(0).to_csv(tmp_path / "pilot_scores.csv", index=False)
    old.to_csv(tmp_path / "eval_scores.csv", index=False)
    before = E.load_answers(tmp_path)
    pd.concat([old, new]).to_csv(tmp_path / "eval_scores.csv", index=False)
    pd.testing.assert_frame_equal(E.load_answers(tmp_path), before)
    assert len(E.load_scores(tmp_path)) == len(old)
    both = F.load_answers(tmp_path)
    assert set(both["arm"]) == set(F.WIDE) and len(both) == len(old) + len(new)
    t, kept, left_out = F.table(both, "eval", F.WIDE)
    assert t.names == F.WIDE and t.names[t.ref] == "opus-xhigh" and len(kept) == 3 and left_out == []
