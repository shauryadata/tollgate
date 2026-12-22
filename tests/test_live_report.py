"""From finished answers to the committed tables and the pilot's numbers, on the fake API and on hand-made tables."""

import json
import math

import pandas as pd
import pytest
from live_fakes import Bench

from tollgate.live import export, report
from tollgate.live.grade import grade_all
from tollgate.live.report import (
    noise,
    pilot,
    plan_grid,
    precision,
    recommend,
    share,
    shared_misses,
    spread,
    wilson,
)
from tollgate.live.store import Store


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path / "live")


def evaluations(bench):
    """Even tasks have the right answer (B), which is what the fake API always says."""
    return {t: {"answer": "BC"[i % 2], "labels": "ABCD"} for i, t in enumerate(bench.manifest["task_id"])}


def fake_container(folder, limit):
    job = json.loads((folder / "input.json").read_text())
    graded = [{"answer_id": a["answer_id"], "passed": True, "tests_run": 1, "code_chars": 3, "error_code": None,
               "error": "", "solution_seconds": 0.1} for a in job["answers"]]
    fake_container.calls += 1
    (folder / "output.json").write_text(json.dumps({"seconds": 0.1, "graded": graded}))


def grade(bench):
    fake_container.calls = 0
    return grade_all(bench.config, Store("2A", bench.folder), evaluations(bench), container=fake_container,
                     sample_of=lambda task: ("{}", 1), say=lambda line: None)


def exported(bench, tmp_path, monkeypatch):
    cells = bench.manifest.assign(model_id="glm-5.3", quality=1, cost_usd=0.002, input_tokens=9, output_tokens=99)
    monkeypatch.setattr(export, "bank_table", lambda ids: cells[export.BANK])
    export.export(bench.config, Store("2A", bench.folder), bench.manifest, tmp_path / "out")
    return report.load_tables(tmp_path / "out")


@pytest.mark.parametrize("successes, n, low, high", [
    (8, 10, 0.4901624715, 0.9433178485), (0, 10, 0.0, 0.2775327998), (10, 10, 0.7224672002, 1.0)])
def test_wilson_matches_published_values(successes, n, low, high):
    assert wilson(successes, n) == pytest.approx((low, high), abs=1e-9)


def test_shares_and_spreads_of_nothing_are_not_numbers():
    assert math.isnan(share(0, 0)["share"]) and spread(pd.Series([], dtype=float))["n"] == 0
    assert spread(pd.Series([1.0, 2.0, 3.0, 10.0])) == {"n": 4, "mean": 4.0, "median": 2.5, "p95": pytest.approx(8.95),
                                                        "max": 10.0}


def test_the_whole_path_from_requests_to_numbers(bench, tmp_path, monkeypatch):
    bench.runner().run_single("smoke")
    for run in ("p1", "p2", "p3"):
        assert bench.runner().run_batches(run)
    bench.runner().run_single("p4")
    grades = grade(bench)
    assert fake_container.calls == 88 and len(grades) == 18 + 1080 + 640 + 60 + 150
    again = grade(bench)
    assert fake_container.calls == 0 and again["graded_at"].tolist() == grades["graded_at"].tolist()

    tables = exported(bench, tmp_path, monkeypatch)
    scores = tables["pilot_scores"]
    assert len(scores) == len(grades) and scores["billed_cost_usd"].sum() == pytest.approx(bench.server.billed)
    assert tables["pilot_spend"]["billed_usd"].sum() == pytest.approx(bench.server.billed)
    text = "".join((tmp_path / "out" / f"{name}.csv").read_text() for name in report.TABLES)
    assert "Question about" not in text and "the answer is" not in text

    result = pilot(tables, bench.config, bench.manifest, "opus-med")
    row = next(r for r in result["results"] if (r["arm"], r["family"]) == ("sonnet-low", "mmlu_pro"))
    assert row["quality"]["count"] == 64 and row["tasks"] == 128 and row["run"] == "p1"
    assert row["thinking_tokens"]["mean"] == 50 and row["visible_tokens"]["mean"] == 50
    assert {r["arm"] for r in result["results"] if r["thought"]["share"] != 1} == {"haiku-off"}
    assert next(r for r in result["results"] if r["arm"] == "opus-med")["run"] == "p3"
    assert [n["correctness_changed"]["count"] for n in result["noise"]] == [0] * 5
    same = result["same_tasks_as_extra_arm"]["results"]
    assert len(same) == 12 and {r["tasks"] for r in same} == {30}
    asked = {(x["arm"], x["family"]): x["requests"] for x in result["latency"]["results"]}
    assert asked["opus-xhigh", "mmlu_pro"] == 20 and asked["haiku-off", "livecodebench"] == 10
    assert result["spend"]["total"]["billed_usd"] == pytest.approx(bench.server.billed)
    before = {r["run"]: r["projected_before_usd"] for r in result["spend"]["runs"]}
    assert set(before) == {"smoke", "p1", "p2", "p3", "p4"} and min(before.values()) > 0

    grid = plan_grid(scores, bench.config, "opus-med")
    assert len(grid["plans"]) == 24
    unit = {(u["arm"], u["family"]): u for u in grid["unit_costs"]}
    five = [a for a in bench.config.arms if a != "opus-med"]
    plans = {(p["mmlu_pro"], p["livecodebench"], p["with_extra_arm"]): p for p in grid["plans"]}
    plan = plans[1500, 150, False]
    assert plan["calibration_usd"] == 0
    by_hand = sum(1650 * unit[a, "mmlu_pro"]["batch_usd"] + 165 * unit[a, "livecodebench"]["batch_usd"]
                  + 20 * unit[a, "mmlu_pro"]["live_usd"] + 10 * unit[a, "livecodebench"]["live_usd"] for a in five)
    assert plan["total_usd"] == pytest.approx(1.25 * by_hand)
    assert sum(plan["usd_by_arm"].values()) == pytest.approx(plan["total_usd"])
    assert set(plan["usd_by_arm"]) == set(five)
    more = plans[1500, 0, True]
    # The sixth arm answered 30 of the 128 calibration tasks, so Part B would have to buy the other 98.
    assert more["calibration_usd"] == pytest.approx(1.25 * 98 * unit["opus-med", "mmlu_pro"]["batch_usd"])


def test_failed_answers_score_zero_and_count_as_api_errors(bench, tmp_path, monkeypatch):
    bench.server.outcome = lambda custom_id, params: "expired" if "-000000-" in custom_id else "succeeded"
    bench.runner().run_batches("p3")
    grades = grade(bench).set_index("request_id")
    assert grades.loc["p3-opus-med-000000-s0-a3", ["quality", "outcome"]].tolist() == [0, "failed"]
    tables = exported(bench, tmp_path, monkeypatch)
    row = next(r for r in pilot(tables, bench.config, bench.manifest, "opus-med")["results"]
               if r["family"] == "mmlu_pro")
    assert row["tasks"] == 30 and row["quality"]["of"] == 30 and row["input_tokens"]["n"] == 29
    assert row["api_errors"]["count"] == 3 and row["api_errors"]["of"] == 32


def test_export_refuses_answers_without_a_grade(bench, tmp_path, monkeypatch):
    bench.runner().run_batches("p3")
    with pytest.raises(ValueError, match="60 answers have no grade"):
        exported(bench, tmp_path, monkeypatch)


def test_precision_uses_the_pair_of_arms_that_disagrees_most():
    right = {"a": [1, 1, 1, 1, 0], "b": [1, 1, 1, 0, 0], "c": [0, 0, 1, 1, 1], "left out": [0, 0, 0, 0, 1]}
    rows = pd.DataFrame([{"run": "p1", "arm": arm, "family": "mmlu_pro", "task_id": f"t{i}", "quality": q}
                         for arm, values in right.items() for i, q in enumerate(values)])
    result, = precision(rows, "left out")
    # b against c: right on 1, 1, 0, -1, -1 more tasks, so the mean gap is 0 and its variance 4/5.
    assert result["pair"] == ["b", "c"] and result["disagree"]["count"] == 4
    assert result["half_width"]["2000"] == pytest.approx(1.95996 * math.sqrt(0.8 / 2000), rel=1e-5)


def test_the_recommended_plan_is_the_largest_within_the_limit():
    def entry(n, usd, extra=False):
        return {"mmlu_pro": n, "livecodebench": 300, "with_extra_arm": extra, "total_usd": usd,
                "fits": {"60": usd <= 60}}

    def on_same(arm, right, usd):
        return {"arm": arm, "family": "mmlu_pro", "tasks": 30, "quality": {"count": right},
                "list_cost_usd": {"mean": usd}}

    plan = {"plans": [entry(1500, 44), entry(2000, 56), entry(3000, 79), entry(4000, 103), entry(2000, 80, True)],
            "precision": [{"family": "mmlu_pro", "half_width": {"2000": 0.015, "4000": 0.0104}}], "extra_arm": "b"}
    pilot_numbers = {"arms": [{"arm": "a", "model": "m"}, {"arm": "b", "model": "m"}],
                     "same_tasks_as_extra_arm": {"results": [on_same("a", 30, 0.02), on_same("b", 30, 0.018)]}}
    best = recommend(plan, pilot_numbers, 2000, 300, 60)
    assert best["total_usd"] == 56 and best["reason"].count(". ") == 1  # two sentences
    for part in ("$60 a month", "about 1.5 points", "$47 more to reach 1.0", "the 30 tasks", "10% to 10% less"):
        assert part in best["reason"]
    with pytest.raises(ValueError, match="not the largest"):
        recommend(plan, pilot_numbers, 1500, 300, 60)
    pilot_numbers["same_tasks_as_extra_arm"]["results"][1]["quality"]["count"] = 29
    with pytest.raises(ValueError, match="no longer score the same"):
        recommend(plan, pilot_numbers, 2000, 300, 60)


def test_shared_misses_compare_letters_on_the_best_arms_mistakes():
    letters = {"best": ["A", "B", "C", None], "other": ["A", "B", "D", "E"], "third": ["B", "B", "C", "A"]}
    right = {"best": [1, 0, 0, 0], "other": [1, 0, 0, 0], "third": [0, 0, 0, 0]}
    rows = pd.DataFrame([{"run": "p1", "family": "mmlu_pro", "arm": arm, "task_id": f"t{i}", "quality": right[arm][i],
                          "parsed_answer": letters[arm][i]} for arm in letters for i in range(4)])
    rows.loc[(rows["arm"] == "best") & (rows["task_id"] == "t0"), "quality"] = 1
    rows = pd.concat([rows, rows[rows["arm"] == "best"].assign(task_id=lambda r: "u" + r["task_id"], quality=1)])
    bank = pd.DataFrame({"task_id": ["t1", "t1", "t2"], "quality": [1, 1, 0]})
    result = shared_misses(rows, bank)
    assert result["arm"] == "best" and result["missed"] == 2  # an answer without a letter shows nothing
    assert result["same_letter"] == {"other": 1, "third": 2}
    assert result["crowd_against_the_key"] == {"arms_at_least": 3, "tasks": 1, "with_the_best_arm": 1}  # t1
    assert result["tasks"] == [{"task_id": "t1", "bank_models_right": 2}, {"task_id": "t2", "bank_models_right": 0}]


def test_a_crowd_can_be_wrong_without_the_best_arm():
    letters = {"best": "ABA", "a": "BBA", "b": "BBA", "c": "BCA"}  # the key is A for every task
    rows = pd.DataFrame([{"run": "p1", "family": "mmlu_pro", "arm": arm, "task_id": f"t{i}", "parsed_answer": x,
                          "quality": int(x == "A")} for arm, word in letters.items() for i, x in enumerate(word)])
    crowd = shared_misses(rows, pd.DataFrame({"task_id": [], "quality": []}))["crowd_against_the_key"]
    assert crowd == {"arms_at_least": 3, "tasks": 2, "with_the_best_arm": 1}


def test_noise_counts_changed_letters_and_changed_correctness():
    letters = {"p1": ["A", "B", None, "D"], "p2": ["A", "C", None, "B"]}
    right = {"p1": [1, 0, 0, 1], "p2": [1, 0, 0, 0]}
    rows = pd.DataFrame([{"task_id": f"t{i}", "family": "mmlu_pro", "arm": "x", "run": run, "quality": right[run][i],
                          "parsed_answer": letters[run][i]} for run in letters for i in range(4)])
    result, = noise(rows, ["x", "arm with no rows"])
    assert result["letter_changed"]["count"] == 2 and result["correctness_changed"]["count"] == 1
    assert (result["quality_first"], result["quality_second"]) == (0.5, 0.25)
