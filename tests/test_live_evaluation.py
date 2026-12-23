"""From the committed rows to tables of tasks and options, and the numbers about single arms. All rows are made up."""

import numpy as np
import pandas as pd
import pytest

from tollgate.live import evaluation as E
from tollgate.live.report import wilson
from tollgate.live.routing import Table


@pytest.fixture
def world(monkeypatch):
    """Six evaluation tasks in the manifest's order, answered by all six arms and the bank's five models."""
    m = pd.DataFrame({"task_id": ["m:2", "m:1", "m:3", "c:1", "c:2", "m:9"],
                      "family": ["mmlu_pro"] * 3 + ["livecodebench"] * 2 + ["mmlu_pro"],
                      "subset": ["law", "math", "law", "easy", "hard", "law"], "split": "eval",
                      "order": [0, 1, 2, 0, 1, 1500], "task_index": range(6)})
    monkeypatch.setattr(E, "load_manifest", lambda: m)
    rows = [{"task_id": t, "family": f, "arm": arm, "run": "c1", "sample_index": 0, "quality": (i + j) % 2,
             "prompt": "answer_only" if f == "mmlu_pro" else "bank",
             "outcome": "correct" if (i + j) % 2 else "wrong", "status": "succeeded", "thinking_tokens": 10 * (j % 3),
             "list_cost_usd": 0.001 * (j + 1), "output_tokens": 100}
            for i, (t, f) in enumerate(zip(m["task_id"][:5], m["family"], strict=False))
            for j, arm in enumerate(E.CLAUDE6)]
    bank = pd.DataFrame([{"task_id": t, "model_id": model, "quality_ours": 1, "quality_bank": 0, "cost_usd": 0.01}
                         for t in m["task_id"][:5] for model in E.BANK5])
    return pd.DataFrame(rows), bank


def answers_from(tmp_path, monkeypatch, rows):
    empty = rows.head(0)
    for name, part in (("pilot_scores", empty), ("eval_scores", rows)):
        part.to_csv(tmp_path / f"{name}.csv", index=False)
    return E.load_answers(tmp_path)


def test_the_table_keeps_the_fixed_order_and_every_option(world, tmp_path, monkeypatch):
    rows, bank = world
    t, kept, left_out = E.table(answers_from(tmp_path, monkeypatch, rows), bank, "eval")
    assert kept["task_id"].tolist() == ["m:2", "m:1", "m:3", "c:1", "c:2"] and left_out == []
    assert t.names == E.CLAUDE6 + E.BANK5 and t.names[t.ref] == "opus-xhigh" and t.Q.shape == (5, 11)
    assert t.Q[1].tolist() == [1, 0, 1, 0, 1, 0] + [1] * 5 and t.C[0, :6] == pytest.approx(np.arange(1, 7) / 1000)
    assert t.category.tolist() == ["mmlu_pro:law", "mmlu_pro:math", "mmlu_pro:law", "livecodebench:easy",
                                   "livecodebench:hard"]
    theirs, _, _ = E.table(answers_from(tmp_path, monkeypatch, rows), bank, "eval", grade="quality_bank")
    assert theirs.Q[:, 6:].sum() == 0 and np.array_equal(theirs.Q[:, :6], t.Q[:, :6])
    fewer, kept, _ = E.table(answers_from(tmp_path, monkeypatch, rows), bank, "eval", without={"m:1"})
    assert len(fewer.Q) == 4 and "m:1" not in set(kept["task_id"])


def test_a_task_without_an_answer_from_every_arm_is_left_out_and_counted(world, tmp_path, monkeypatch):
    rows, bank = world
    rows.loc[(rows["task_id"] == "m:3") & (rows["arm"] == "sonnet-low"), "status"] = "expired"
    t, kept, left_out = E.table(answers_from(tmp_path, monkeypatch, rows), bank, "eval")
    assert left_out == ["m:3"] and len(t.Q) == len(kept) == 4


def test_two_answers_for_one_sample_are_an_error(world, tmp_path, monkeypatch):
    rows, _ = world
    with pytest.raises(ValueError, match="two answers"):
        answers_from(tmp_path, monkeypatch, pd.concat([rows, rows.head(1)]))


def test_answers_to_the_old_wording_and_from_the_retired_arm_never_mix_in(world, tmp_path, monkeypatch):
    rows, _ = world
    choice = rows[rows["family"] == "mmlu_pro"]
    old = choice.assign(run="b1", prompt="bank", quality=1 - choice["quality"])  # the same tasks, the same sample
    retired = rows.head(1).assign(run="b1", arm="haiku-off", prompt="bank")
    probe = choice.head(1).assign(run="cprobe")
    found = answers_from(tmp_path, monkeypatch, pd.concat([old, retired, probe, rows]))
    assert len(found) == len(rows) and set(found["run"]) == {"c1"} and set(found["arm"]) == set(E.CLAUDE6)
    assert found["quality"].tolist() == rows["quality"].tolist()
    assert len(E.load_scores(tmp_path)) == len(rows) + len(old) + 2  # the side tables can still see all of it


def test_a_weighted_share_with_equal_weights_is_the_plain_one():
    hits = np.array([1, 1, 1, 0, 1.0])
    found = E.weighted_share(hits, np.ones(5))
    assert (found["low"], found["high"]) == pytest.approx(wilson(4, 5)) and found["share"] == pytest.approx(0.8)
    uneven = E.weighted_share(hits, np.array([1, 1, 1, 7, 1.0]))
    assert uneven["share"] == pytest.approx(4 / 11) and uneven["effective_tasks"] == pytest.approx(121 / 53)


def test_single_arms_weigh_the_families_like_the_bank(world, tmp_path, monkeypatch):
    rows, bank = world
    rows.loc[(rows["task_id"] == "c:1") & (rows["arm"] == "haiku-med"), ["outcome", "quality"]] = ["truncated", 0]
    answers = answers_from(tmp_path, monkeypatch, rows)
    t, kept, _ = E.table(answers, bank, "eval")
    found = {(r["workload"], r["option"]): r for r in E.single_arms(t, kept, answers)}
    assert len(found) == 3 * 11
    quality = [found[w, "haiku-low"]["quality"]["share"] for w in ("mmlu_pro", "livecodebench", "pooled")]
    assert quality[2] == pytest.approx((11904 * quality[0] + 967 * quality[1]) / 12871)
    assert found["livecodebench", "haiku-med"]["cut_off"]["share"] == 0.5
    assert found["pooled", "haiku-med"]["cut_off"]["share"] == pytest.approx(0.5 * 967 / 12871)
    assert found["pooled", "opus-xhigh"]["cost_share_of_reference"] == 1 and "refused" not in found["pooled", "glm-5.3"]


def test_effort_is_compared_on_the_same_tasks(world, tmp_path, monkeypatch):
    rows, bank = world
    answers = answers_from(tmp_path, monkeypatch, rows)
    t, kept, _ = E.table(answers, bank, "eval")
    steps = {(r["family"], r["from"], r["to"]): r for r in E.effort_steps(t, kept, answers)}
    assert len(steps) == 2 * 4
    step = steps["mmlu_pro", "haiku-low", "haiku-med"]
    # Right on tasks 1, 0, 1 against 0, 1, 0: one better, two worse.
    assert (step["quality"]["better"], step["quality"]["worse"]) == (1, 2) or (
        step["quality"]["better"], step["quality"]["worse"]) == (2, 1)
    assert step["quality"]["difference"] == pytest.approx(
        (step["quality"]["better"] - step["quality"]["worse"]) / 3)
    assert step["cost_ratio"] == pytest.approx(2) and step["from_thought"]["count"] == 0
    assert step["to_thought"]["count"] == 3


def test_a_paired_interval_uses_only_tasks_that_changed():
    a, b = np.zeros(100), np.r_[np.ones(10), np.zeros(90)]
    found = E.paired(a, b)
    half = 1.959964 * np.sqrt(0.1 * 0.9 * 100 / 99) / 10
    assert (found["low"], found["high"]) == pytest.approx((0.1 - half, 0.1 + half), abs=1e-6)
    assert (found["better"], found["worse"], found["tasks"]) == (10, 0, 100)


def test_noise_counts_answers_that_changed_sides(world, tmp_path, monkeypatch):
    rows, _ = world
    again = rows[rows["family"] == "mmlu_pro"].assign(run="c2", sample_index=1)
    again.loc[again["task_id"] == "m:1", "quality"] = 1 - again["quality"]
    found = {(r["arm"], r["family"]): r for r in E.noise(answers_from(tmp_path, monkeypatch, pd.concat([rows, again])))}
    assert set(found) == {(arm, "mmlu_pro") for arm in E.CLAUDE6}  # nobody answered a coding task twice
    row = found["haiku-low", "mmlu_pro"]
    assert row["changed"]["count"] == 1 and row["tasks"] == 3
    assert (row["quality_first"], row["quality_second"]) == pytest.approx((1 / 3, 0))


def test_two_answers_pair_the_same_tasks_in_the_same_order(world, tmp_path, monkeypatch):
    rows, bank = world
    again = rows[rows["task_id"].isin(["m:3", "m:2", "c:2"])].assign(run="c2", sample_index=1)
    again["quality"] = 1 - again["quality"]
    again.loc[(again["task_id"] == "c:2") & (again["arm"] == "opus-xhigh"), "status"] = "errored"
    first, second, counts = E.two_answers(answers_from(tmp_path, monkeypatch, pd.concat([rows, again])), bank)
    assert counts == {"cal": 0, "eval": 2} and first.names == E.CLAUDE6 and first.ref == 5
    assert np.array_equal(first.Q, 1 - second.Q) and np.array_equal(first.C, second.C) and len(first.Q) == 2


def test_every_category_lists_every_arm():
    t = Table(E.CLAUDE6, 5, np.ones((3, 6)), np.ones((3, 6)), np.array(["mmlu_pro", "livecodebench", "mmlu_pro"]),
              np.array(["mmlu_pro:law", "livecodebench:easy", "mmlu_pro:law"]))
    rows = E.by_category(t)
    assert [r["category"] for r in rows[::6]] == ["mmlu_pro:law", "livecodebench:easy"] and len(rows) == 12
    assert rows[0]["quality"]["count"] == rows[0]["tasks"] == 2


def test_what_the_token_limit_took():
    first = pd.DataFrame([{"arm": "haiku-med", "family": "livecodebench", "task_id": f"c:{i}", "outcome": o}
                          for i, o in enumerate(["truncated", "truncated", "truncated", "wrong"])])
    second = [(1, "correct"), (0, "truncated"), (1, "correct")]
    again = pd.DataFrame([{"arm": "haiku-med", "task_id": f"c:{i}", "quality": q, "outcome": o, "output_tokens": 30_000,
                           "list_cost_usd": 0.02} for i, (q, o) in enumerate(second)])
    rows = {(r["arm"], r["family"]): r for r in E.token_limit(first, again, {"mmlu_pro": 1500, "livecodebench": 967})}
    row = rows["haiku-med", "livecodebench"]
    assert (row["cut_off"], row["asked_again"], row["right_with_more_room"], row["still_cut_off"]) == (3, 3, 2, 1)
    assert row["quality_it_would_add"] == pytest.approx(2 / 967) and row["list_cost_usd"] == pytest.approx(0.06)
    nothing = rows["opus-xhigh", "mmlu_pro"]
    assert nothing["cut_off"] == 0 and nothing["output_tokens_mean"] is None


def test_the_committed_flags_split_into_text_rules_and_gate_2a_findings():
    by_text, from_answers = E.load_flags()
    assert from_answers == {"mmlu_pro:3725", "livecodebench:arc188_c"} and len(by_text) == 24
    assert not by_text & from_answers
