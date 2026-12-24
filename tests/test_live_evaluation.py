"""From the committed rows to tables of tasks and options, and the numbers about single arms. All rows are made up."""

import numpy as np
import pandas as pd
import pytest

from tollgate.live import evaluation as E
from tollgate.live.report import wilson
from tollgate.live.routing import Table


@pytest.fixture
def world(monkeypatch):
    """Six evaluation tasks in the manifest's order, answered by all five arms and the bank's five models."""
    m = pd.DataFrame({"task_id": ["m:2", "m:1", "m:3", "c:1", "c:2", "m:9"],
                      "family": ["mmlu_pro"] * 3 + ["livecodebench"] * 2 + ["mmlu_pro"],
                      "subset": ["law", "math", "law", "easy", "hard", "law"], "split": "eval",
                      "order": [0, 1, 2, 0, 1, 4000], "task_index": range(6)})
    monkeypatch.setattr(E, "load_manifest", lambda: m)
    rows = [{"task_id": t, "family": f, "arm": arm, "run": "c1", "sample_index": 0, "quality": (i + j) % 2,
             "prompt": "answer_only" if f == "mmlu_pro" else "bank",
             "outcome": "correct" if (i + j) % 2 else "wrong", "status": "succeeded", "thinking_tokens": 10 * (j % 3),
             "list_cost_usd": 0.001 * (j + 1), "output_tokens": 100}
            for i, (t, f) in enumerate(zip(m["task_id"][:5], m["family"], strict=False))
            for j, arm in enumerate(E.CLAUDE5)]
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
    assert t.names == E.CLAUDE5 + E.BANK5 and t.names[t.ref] == "opus-xhigh" and t.Q.shape == (5, 10)
    assert t.Q[1].tolist() == [1, 0, 1, 0, 1] + [1] * 5 and t.C[0, :5] == pytest.approx(np.arange(1, 6) / 1000)
    assert t.category.tolist() == ["mmlu_pro:law", "mmlu_pro:math", "mmlu_pro:law", "livecodebench:easy",
                                   "livecodebench:hard"]
    theirs, _, _ = E.table(answers_from(tmp_path, monkeypatch, rows), bank, "eval", grade="quality_bank")
    assert theirs.Q[:, 5:].sum() == 0 and np.array_equal(theirs.Q[:, :5], t.Q[:, :5])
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
    assert len(found) == len(rows) and set(found["run"]) == {"c1"} and set(found["arm"]) == set(E.CLAUDE5)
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
    assert len(found) == 3 * 10
    quality = [found[w, "sonnet-low"]["quality"]["share"] for w in ("mmlu_pro", "livecodebench", "pooled")]
    assert quality[2] == pytest.approx((11904 * quality[0] + 967 * quality[1]) / 12871)
    assert found["livecodebench", "haiku-med"]["cut_off"]["share"] == 0.5
    assert found["pooled", "haiku-med"]["cut_off"]["share"] == pytest.approx(0.5 * 967 / 12871)
    assert found["pooled", "opus-xhigh"]["cost_share_of_reference"] == 1 and "refused" not in found["pooled", "glm-5.3"]


def test_effort_is_compared_on_the_same_tasks(world, tmp_path, monkeypatch):
    rows, bank = world
    answers = answers_from(tmp_path, monkeypatch, rows)
    t, kept, _ = E.table(answers, bank, "eval")
    steps = {(r["family"], r["from"], r["to"]): r for r in E.effort_steps(t, kept, answers)}
    assert len(steps) == 2 * 2
    step = steps["mmlu_pro", "haiku-med", "haiku-high"]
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
    assert set(found) == {(arm, "mmlu_pro") for arm in E.CLAUDE5}  # nobody answered a coding task twice
    row = found["haiku-med", "mmlu_pro"]
    assert row["changed"]["count"] == 1 and row["tasks"] == 3
    assert (row["quality_first"], row["quality_second"]) == pytest.approx((1 / 3, 0))


def test_two_answers_pair_the_same_tasks_in_the_same_order(world, tmp_path, monkeypatch):
    rows, bank = world
    again = rows[rows["task_id"].isin(["m:3", "m:2", "c:2"])].assign(run="c2", sample_index=1)
    again["quality"] = 1 - again["quality"]
    again.loc[(again["task_id"] == "c:2") & (again["arm"] == "opus-xhigh"), "status"] = "errored"
    first, second, counts = E.two_answers(answers_from(tmp_path, monkeypatch, pd.concat([rows, again])), bank)
    assert counts == {"cal": 0, "eval": 2} and first.names == E.CLAUDE5 and first.ref == 4
    assert np.array_equal(first.Q, 1 - second.Q) and np.array_equal(first.C, second.C) and len(first.Q) == 2


def test_every_category_lists_every_arm():
    t = Table(E.CLAUDE5, 4, np.ones((3, 5)), np.ones((3, 5)), np.array(["mmlu_pro", "livecodebench", "mmlu_pro"]),
              np.array(["mmlu_pro:law", "livecodebench:easy", "mmlu_pro:law"]))
    rows = E.by_category(t)
    assert [r["category"] for r in rows[::5]] == ["mmlu_pro:law", "livecodebench:easy"] and len(rows) == 10
    assert rows[0]["quality"]["count"] == rows[0]["tasks"] == 2


def test_what_the_token_limit_took():
    first = pd.DataFrame([{"arm": "haiku-med", "family": "livecodebench", "task_id": f"c:{i}", "outcome": o}
                          for i, o in enumerate(["truncated", "truncated", "truncated", "wrong"])])
    second = [(1, "correct"), (0, "truncated"), (1, "correct")]
    again = pd.DataFrame([{"arm": "haiku-med", "task_id": f"c:{i}", "quality": q, "outcome": o, "output_tokens": 30_000,
                           "list_cost_usd": 0.02} for i, (q, o) in enumerate(second)])
    rows = {(r["arm"], r["family"]): r for r in E.token_limit(first, again, {"mmlu_pro": 4000, "livecodebench": 967})}
    row = rows["haiku-med", "livecodebench"]
    assert (row["cut_off"], row["asked_again"], row["right_with_more_room"], row["still_cut_off"]) == (3, 3, 2, 1)
    assert row["quality_it_would_add"] == pytest.approx(2 / 967) and row["list_cost_usd"] == pytest.approx(0.06)
    nothing = rows["opus-xhigh", "mmlu_pro"]
    assert nothing["cut_off"] == 0 and nothing["output_tokens_mean"] is None


def test_the_banks_models_meet_claude_on_coding_only():
    assert E.workloads("all10") == ("livecodebench",) and E.MENUS["all10"][0] == E.CLAUDE5 + E.BANK5
    assert all(E.workloads(m) == ("pooled", "mmlu_pro", "livecodebench") for m in ("claude5", "claude3", "bank5"))


def scored(arm, run, prompt, values, sample=0, family="mmlu_pro", **more):
    row = {"arm": arm, "run": run, "prompt": prompt, "sample_index": sample, "family": family, "status": "succeeded",
           "list_cost_usd": 0.004, "input_tokens": 1500, "output_tokens": 300, "thinking_tokens": 100}
    return [{**row, "task_id": f"{family[0]}:{i}", "quality": int(q == 1), **more, "outcome": {
        1: "correct", 0: "wrong", "r": "refused", "x": "truncated"}[q]} for i, q in enumerate(values)]


def test_the_two_prompts_are_compared_question_by_question(monkeypatch):
    monkeypatch.setattr(E, "tasks_of", lambda split: pd.DataFrame({"task_id": [f"m:{i}" for i in range(4)] + ["l:0"],
                                                                  "family": ["mmlu_pro"] * 4 + ["livecodebench"]}))
    new = {"list_cost_usd": 0.001, "input_tokens": 300, "output_tokens": 420, "thinking_tokens": 400}
    rows = pd.DataFrame([
        *scored("haiku-med", "p1", "bank", [1, 1, 0, 0]), *scored("haiku-med", "p2", "bank", [1, 0, 0, 0], 1),
        *scored("haiku-med", "c0", "answer_only", [1, 1, 1, 0], **new),
        *scored("haiku-med", "c0", "answer_only", [1, 1, 0, "r"], 1, **new),
        *scored("haiku-med", "cprobe", "answer_only", [0, 0, 0, 0], **new),   # a probe is not a sample
        *scored("sonnet-low", "c0", "answer_only", [1, 1, 1, 1]),             # no answers to the old prompt here
        *scored("haiku-off", "p1", "bank", [1, 1, 1, 1])])
    row, = E.prompts_compared(rows)
    assert (row["arm"], row["tasks"], row["bank"]["answers"], row["answer_only"]["answers"]) == ("haiku-med", 4, 8, 8)
    assert (row["bank"]["quality"], row["answer_only"]["quality"]) == (3 / 8, 5 / 8)
    # Question by question: 1 to 1, 0.5 to 1, 0 to 0.5, 0 to 0.
    assert row["quality"]["difference"] == pytest.approx(0.25) and row["quality"]["tasks"] == 4
    assert (row["quality"]["better"], row["quality"]["worse"]) == (2, 0)
    d = np.array([0, 0.5, 0.5, 0])
    assert row["quality"]["high"] - 0.25 == pytest.approx(E.Z * d.std(ddof=1) / 2)
    assert (row["bank"]["visible_tokens"], row["answer_only"]["visible_tokens"]) == (200, 20)
    assert row["cost_ratio"] == pytest.approx(0.25) and row["answer_only"]["refused"] == 1


def test_the_retired_arms_are_counted_with_and_without_their_refusals():
    rows = pd.DataFrame([*scored("haiku-off", "b1", "bank", [1, 0, "r", "r"]),
                         *scored("haiku-off", "b1", "bank", [1, 1, "x"], family="livecodebench"),
                         *scored("haiku-low", "c0", "bank", [1, "r"], family="livecodebench"),
                         *scored("haiku-low", "cprobe", "bank", ["r"], family="livecodebench"),
                         *scored("haiku-med", "b1", "bank", [1, 1, 1, 1])])
    choice, code, low = E.retired_arms(rows)
    assert (choice["arm"], choice["run"], choice["family"], choice["tasks"]) == ("haiku-off", "b1", "mmlu_pro", 4)
    assert (choice["quality"]["count"], choice["quality"]["of"]) == (1, 4)
    assert (choice["quality_when_answered"]["of"], choice["refused"]["count"]) == (2, 2)
    assert code["refused"]["count"] == 0 and code["cut_off"]["count"] == 1 and code["quality"]["share"] == 2 / 3
    assert (low["arm"], low["run"], low["refused"]["count"], low["refused"]["of"]) == ("haiku-low", "c0", 1, 2)


def test_refused_coding_answers_are_counted_apart_by_thinking():
    code = {"family": "livecodebench"}
    rows = pd.DataFrame([*scored("haiku-low", "c0", "bank", ["r", 1, 0], **code, thinking_tokens=0),
                         *scored("haiku-low", "c0", "bank", [1, 1], **code),
                         *scored("haiku-low", "c0", "answer_only", ["r"], thinking_tokens=0)])
    found = {r["arm"]: r for r in E.refused_without_thinking(rows)}
    low = found["haiku-low"]
    assert (low["without_thinking"]["count"], low["without_thinking"]["of"]) == (1, 3)
    assert (low["with_thinking"]["count"], low["with_thinking"]["of"]) == (0, 2)
    assert found["opus-xhigh"]["with_thinking"]["of"] == 0 and len(found) == 7


def test_refusals_are_counted_by_prompt():
    rows = pd.DataFrame([*scored("sonnet-low", "p1", "bank", [1, 1]),
                         *scored("sonnet-low", "b1", "bank", ["r", "r", 1]),
                         *scored("sonnet-low", "c0", "answer_only", [1, 1]),
                         *scored("sonnet-low", "c1", "answer_only", [1, "r"]),
                         *scored("haiku-off", "b1", "bank", ["r"], family="livecodebench")])
    found = {(r["group"], r["arm"]): (r["refused"]["count"], r["refused"]["of"]) for r in E.refusals(rows)}
    assert found == {("MMLU-Pro, the bank's prompt, Dec 22", "sonnet-low"): (0, 2),
                     ("MMLU-Pro, the bank's prompt, Dec 23, block 1", "sonnet-low"): (2, 3),
                     ("MMLU-Pro, the answer-only prompt", "sonnet-low"): (1, 4),
                     ("LiveCodeBench, from Dec 23 on", "haiku-off"): (1, 1)}


def test_the_committed_flags_split_into_text_rules_and_gate_2a_findings():
    by_text, from_answers = E.load_flags()
    assert from_answers == {"mmlu_pro:3725", "livecodebench:arc188_c"} and len(by_text) == 24
    assert not by_text & from_answers


def test_the_rest_of_mmlu_pro_is_priced_from_what_the_main_run_paid():
    spend = pd.DataFrame({"run": ["c1", "c1", "c1", "c2"], "billed_usd": [3.0, 1.0, 100.0, 50.0],
                          "family": ["mmlu_pro", "mmlu_pro", "livecodebench", "mmlu_pro"]})
    found = E.price_of_the_rest(spend, 4000)
    assert (found["tasks_bought"], found["tasks_left"], found["billed_usd"]) == (4000, 11904 - 4000, 4)
    assert found["usd_for_the_rest"] == pytest.approx(4 / 4000 * 7904)
