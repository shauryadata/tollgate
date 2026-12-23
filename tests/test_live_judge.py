"""The judge check: what it asks, which answers it gets, what counts as a verdict, and that no verdict is a score."""

import json
from dataclasses import replace
from functools import partial

import numpy as np
import pandas as pd
import pytest
from live_fakes import Bench

from tollgate.live import __main__ as cli
from tollgate.live import tables
from tollgate.live.build import request_params
from tollgate.live.config import load_config
from tollgate.live.export import NotGraded, graded_answers, scores_table
from tollgate.live.grade import grade_all
from tollgate.live.judge import (
    FAMILY,
    FORMAT,
    draw,
    export_verdicts,
    judge_check,
    judge_config,
    judge_prompts,
    kappa,
    read_verdict,
    task_list,
    verdict_table,
)
from tollgate.live.ledger import CapExceeded
from tollgate.live.preflight import preflight, tokens_per_char, why_not_ready
from tollgate.live.store import Store


class JudgeBench(Bench):
    """P1's multiple-choice answers on the fake API, all (B). Even tasks have the key B, so half are right."""

    def __init__(self, folder, cap=25.0):
        super().__init__(folder, cap)
        self.manifest = self.manifest[self.manifest["family"] == "mmlu_pro"]
        spec = self.config.runs["p1"]
        spec.tasks.pop("livecodebench", None)
        tasks = self.manifest["task_id"]
        self.evaluations = {t: {"answer": "BC"[i % 2], "labels": "ABCD"} for i, t in enumerate(tasks)}
        self.store = Store("2A", folder)
        assert self.runner().run_batches("p1")
        self.grade()

    def grade(self):
        return grade_all(self.config, self.store, self.evaluations, say=lambda line: None)

    def judge(self):
        """The same steps as the command line."""
        config, runner = judge_config(self.config), self.runner()
        answers = draw(config, graded_answers(config, self.store))
        runner.config, runner.manifest = config, task_list(answers)
        runner.prompts = judge_prompts(answers, self.store, self.evaluations)
        return runner

    def verdicts(self):
        return verdict_table(judge_config(self.config), self.store, self.evaluations)

    def check(self, verdicts):
        return judge_check(verdicts, scores_table(self.config, self.store), self.config)


@pytest.fixture
def bench(tmp_path):
    return JudgeBench(tmp_path)


def test_the_judge_is_the_same_arm_with_a_json_format_and_a_short_limit(bench):
    config = judge_config(bench.config)
    assert request_params(config, config.arms["haiku-off"], FAMILY, "Judge this.") == {
        "model": "claude-haiku-5-5", "max_tokens": 200, "messages": [{"role": "user", "content": "Judge this."}],
        "output_config": {"effort": "medium", "format": FORMAT}, "thinking": {"type": "disabled"}}
    assert "format" not in request_params(config, config.arms["haiku-off"], "mmlu_pro", "A task.")["output_config"]
    schema = FORMAT["schema"]
    assert list(schema["properties"]) == schema["required"] == ["final_letter", "matches"]
    assert schema["additionalProperties"] is False  # the API rejects a schema without it


def test_every_missed_answer_is_judged_and_the_rest_is_drawn_from_the_right_ones(bench):
    answers = graded_answers(bench.config, bench.store)
    drawn = draw(bench.config, answers)
    missed = answers[answers["quality"] == 0]["custom_id"]
    assert len(drawn) == 600 and drawn["custom_id"].is_unique
    assert len(missed) == 320 and set(missed) <= set(drawn["custom_id"])
    again = draw(bench.config, answers.sample(frac=1, random_state=1))
    assert again["custom_id"].tolist() == drawn["custom_id"].tolist()
    assert 80 < (drawn["quality"].head(250) == 0).sum() < 190  # the first chunk is a mix, not only misses
    other_run = answers.assign(run="smoke")
    assert not draw(bench.config, pd.concat([answers, other_run]))["run"].eq("smoke").any()


def test_a_judge_run_pays_through_the_ledger_and_changes_no_score(bench):
    before = scores_table(bench.config, bench.store)
    assert bench.judge().run_batches("judge")
    ledger = bench.runner().ledger
    assert ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert [s.estimate.requests for c, s in ledger.chunks.items() if c.startswith("judge-")] == [250, 250, 100]

    pd.testing.assert_frame_equal(scores_table(bench.config, bench.store), before)
    assert len(bench.grade()) == len(before) == 640  # nothing new to grade
    requests, responses = tables.read(bench.store, "requests"), tables.read(bench.store, "responses")
    assert (requests["family"] == FAMILY).sum() == 600
    assert responses["billed_cost_usd"].sum() == pytest.approx(ledger.actual_usd)

    found = bench.check(bench.verdicts())
    assert found["confusion"] == {"right": {"match": 280, "no_match": 0, "no_verdict": 0},
                                  "wrong": {"match": 0, "no_match": 320, "no_verdict": 0},
                                  "no_letter": {"match": 0, "no_match": 0, "no_verdict": 0}}
    assert found["agreement"]["share"] == found["kappa"]["value"] == found["agreement_weighted_to_the_pool"] == 1
    assert found["pool"] == {"answers": 640, "scored_1": 320, "scored_0": 320} and not found["disagreements"]
    sent = len(bench.server.batches)
    assert bench.judge().run_batches("judge") and len(bench.server.batches) == sent  # a second run sends nothing


def test_the_cap_holds_for_the_judge_too(bench):
    sent, bench.cap = len(bench.server.batches), bench.runner().ledger.actual_usd + 0.001
    with pytest.raises(CapExceeded):
        bench.judge().run_batches("judge")
    assert len(bench.server.batches) == sent


def test_nothing_is_sent_before_the_judges_own_prompts_are_measured(bench, tmp_path):
    """The JSON format adds tokens that no measurement of the bank's prompts can show."""
    judge, plain = bench.judge(), Bench(tmp_path / "plain", gate="2B")
    pilot = (plain.config, plain.api(), plain.manifest, plain.prompts, tmp_path / "preflight.json")
    assert "does not cover" in why_not_ready(judge.config, preflight(*pilot))
    report = preflight(*pilot, more=[(judge.config, judge.manifest, judge.prompts)])
    assert why_not_ready(judge.config, report) is None and why_not_ready(plain.config, report) is None
    assert ("haiku-off", FAMILY) in tokens_per_char(report) and not plain.server.batches


def test_too_few_answers_are_nothing_to_judge(bench):
    answers = graded_answers(bench.config, bench.store)
    with pytest.raises(NotGraded, match="needs 600 graded answers and there are 599"):
        draw(bench.config, answers.head(599))


def test_the_preflight_goes_on_without_a_judge(tmp_path, monkeypatch, capsys):
    bench = Bench(tmp_path)
    monkeypatch.setattr(cli, "_runner", lambda config, api=None, gate=None: bench.runner())
    real = load_config()
    monkeypatch.setattr(cli, "load_config", lambda: replace(real, judge={**real.judge, "gate": real.caps["gate"]}))
    monkeypatch.setattr(cli, "refuse_shared_key", lambda: None)
    monkeypatch.setattr(cli, "load_key", lambda: None)
    monkeypatch.setattr("tollgate.live.api.Api", lambda key, config: bench.api())
    monkeypatch.setattr("tollgate.live.preflight.preflight", partial(preflight, file=tmp_path / "preflight.json"))
    for why in ("needs 600 graded answers and there are 0", "60 answers have no grade yet"):
        assert cli.main(["preflight"]) == 0
        printed = capsys.readouterr().out
        assert why in printed and "no problems found" in printed
        bench.runner().run_batches("p3")  # finished answers, not graded


def test_a_judge_that_always_says_yes_has_no_kappa(bench):
    bench.server.verdict = lambda prompt: {"final_letter": "B", "matches": True}
    bench.judge().run_batches("judge")
    found = bench.check(bench.verdicts())
    assert found["agreement"]["count"] == 280 and found["agreement_on"]["scored_0"]["count"] == 0
    assert found["kappa"]["value"] == 0 and found["contradicts_its_letter"] == 320
    assert found["agreement_weighted_to_the_pool"] == pytest.approx(0.5) and len(found["disagreements"]) == 320


def test_a_refused_or_cut_off_verdict_counts_as_none(bench):
    turns = iter(["refusal", "max_tokens"])
    bench.server.stop_reason = lambda params: next(turns, "end_turn")
    bench.judge().run_batches("judge")
    found = bench.check(bench.verdicts())
    assert sum(row["no_verdict"] for row in found["confusion"].values()) == 2
    assert found["agreement"]["count"] == found["agreement"]["of"] == 598


def test_parse_failures_are_counted_apart(bench):
    bench.judge().run_batches("judge")
    verdicts = bench.verdicts()
    first = verdicts.index[verdicts["judge"] == "match"][0]
    verdicts.loc[first, ["grader", "grader_letter"]] = ["no_letter", None]
    failures = bench.check(verdicts)["parse_failures"]
    assert (failures["answers"], failures["judge_would_score_correct"]) == (1, 1)
    assert failures["verdicts"][0]["judge_letter"] == "B"


def test_verdicts_are_refused_when_they_are_missing_or_belong_to_another_prompt(bench, tmp_path):
    config = judge_config(bench.config)
    assert export_verdicts(config, bench.store, bench.evaluations, tmp_path) == []  # the judge has not run
    bench.judge().run_batches("judge")
    csv = export_verdicts(config, bench.store, bench.evaluations, tmp_path)[0].read_text()
    assert "So the answer" not in csv and "Reference letter" not in csv
    bench.evaluations["mmlu_pro:0"] = {"answer": "D", "labels": "ABCD"}
    with pytest.raises(ValueError, match="have no verdict on exactly this prompt"):
        bench.verdicts()


@pytest.mark.parametrize("reply, stop_reason, verdict", [
    ({"final_letter": "C", "matches": True}, "end_turn", ("C", True)),
    ({"final_letter": "c", "matches": False}, "end_turn", ("C", False)),
    ({"final_letter": "None", "matches": False}, "end_turn", (None, False)),
    ({"final_letter": "C", "matches": True}, "refusal", (None, None))])
def test_reading_a_verdict(reply, stop_reason, verdict):
    assert read_verdict(json.dumps(reply), stop_reason) == verdict


def test_kappa_matches_a_worked_example():
    """Two reviewers and 50 grant proposals: 20 both yes, 15 both no, 5 and 10 split. Agreement 0.7, kappa 0.4."""
    assert kappa(np.array([[15, 10], [5, 20]])) == pytest.approx(0.4)
    assert kappa(np.array([[[15, 10], [5, 20]], [[1, 0], [0, 1]]])) == pytest.approx([0.4, 1.0])


def test_the_judge_command_is_a_dry_run_unless_told_otherwise(bench, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_judge_runner", lambda config, api=None, gate=None: bench.judge())
    monkeypatch.setattr(cli, "refuse_shared_key", lambda: None)
    calls = len(bench.server.calls)
    assert cli.main(["judge"]) == 0
    printed = capsys.readouterr().out
    assert "requests         600" in printed and "projected bill   $" in printed and "dry run" in printed
    assert cli.main(["judge", "--execute"]) == 1 and "gate 2A is finished" in capsys.readouterr().out
    assert len(bench.server.calls) == calls
