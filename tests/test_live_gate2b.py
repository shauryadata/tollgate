"""What Gate 2B adds to the harness: blocks, a second gate, asking again with more room, and the stop rule."""

import json
import re
from collections import Counter
from dataclasses import replace

import pytest
from live_fakes import Bench
from test_live_runner import STEPS, Crash

from tollgate.live import export
from tollgate.live.build import run_specs
from tollgate.live.grade import grade_all
from tollgate.live.runner import NeedsAttention
from tollgate.live.status import block_lines, plan_lines, rest_lines, status_lines
from tollgate.live.stop_rule import rest_of_gate, stop_rule
from tollgate.live.store import Store

B1_REQUESTS = 6 * (30 + 21)


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path, cap=70.0, gate="2B")


def sent(bench, run="b1"):
    return [c for c in bench.server.sent_ids() if c.startswith(run + "-")]


def specs(bench, run="b1"):
    return run_specs(bench.config, run, bench.manifest)


# Blocks


def test_blocks_are_the_next_tasks_of_each_family_on_every_arm(bench):
    wanted = specs(bench)
    assert len(wanted) == B1_REQUESTS and len({s.custom_id for s in wanted}) == B1_REQUESTS
    sizes = Counter((s.block, s.arm, s.family) for s in wanted)
    for arm in bench.config.runs["b1"].arms:
        assert [sizes[b, arm, "mmlu_pro"] for b in (1, 2, 3, 4)] == [8, 8, 8, 6]
        assert [sizes[b, arm, "livecodebench"] for b in (1, 2, 3, 4)] == [6, 6, 6, 3]
    tasks = bench.manifest.set_index("task_id")
    assert set(tasks.loc[[s.task_id for s in wanted], "split"]) == {"eval"}
    for arm in ("haiku-off", "opus-xhigh"):  # block after block walks through the manifest in its own order
        order = [tasks.at[s.task_id, "order"] for s in wanted if (s.arm, s.family) == (arm, "mmlu_pro")]
        assert order == list(range(30))


def test_a_block_ends_before_the_next_one_is_sent(bench):
    bench.server.polls_needed = 3
    assert bench.runner().run_batches("b1")
    block = {s.custom_id: s.block for s in specs(bench)}
    batches = [sorted({block[r["custom_id"]] for r in b["requests"]}) for b in bench.server.batches.values()]
    assert all(len(b) == 1 for b in batches) and batches == sorted(batches)  # never two blocks in one batch
    calls = [c for c in bench.server.calls if c[0] == "POST" or c[1].endswith("/results")]
    open_batches, numbers = 0, iter([b[0] for b in batches])
    current = 0
    for method, _ in calls:
        if method == "POST":
            new = next(numbers)
            assert new == current or open_batches == 0, "a new block started while the last one was still out"
            current, open_batches = new, open_batches + 1
        else:
            open_batches -= 1
    first = next(iter(bench.server.batches.values()))["requests"]
    assert {r["params"]["model"] for r in first} == {"claude-haiku-5-5"} and sorted(sent(bench)) == sorted(block)


def test_a_run_can_stop_after_a_block_and_go_on_later(bench):
    assert bench.runner().run_batches("b1", last_block=2)
    block = {s.custom_id: s.block for s in specs(bench)}
    assert {block[c] for c in sent(bench)} == {1, 2} and len(sent(bench)) == 2 * 6 * 14
    before = len(bench.server.batches)
    assert bench.runner().run_batches("b1", last_block=2) and len(bench.server.batches) == before
    assert bench.runner().run_batches("b1")
    assert Counter(sent(bench)) == Counter(list(block))


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("part, method", STEPS)
def test_a_crash_inside_a_block_never_buys_an_answer_twice(bench, part, method, when):
    runner = bench.runner()
    target, count = getattr(runner, part), [0]
    real = getattr(target, method)

    def crashing(*args, **kwargs):
        count[0] += 1
        if count[0] == 14 and when == "before":  # inside the second block
            raise Crash
        value = real(*args, **kwargs)
        if count[0] == 14:
            raise Crash
        return value

    setattr(target, method, crashing)
    with pytest.raises(Crash):
        runner.run_batches("b1")
    assert bench.runner().run_batches("b1")
    assert Counter(sent(bench)) == Counter(s.custom_id for s in specs(bench))
    after = bench.runner().ledger
    assert after.actual_usd == pytest.approx(bench.server.billed, rel=1e-12) and not after.in_flight


def test_requests_that_keep_failing_are_given_up_and_do_not_hold_the_next_block_back(bench):
    bad = specs(bench)[0].custom_id
    bench.server.outcome = lambda custom_id, params: "errored:api_error" if custom_id == bad else "succeeded"
    assert bench.runner().run_batches("b1")
    assert Counter(sent(bench))[bad] == 3 and bench.runner().gave_up("b1") == [bad]
    first = bench.runner().block_counts("b1")[0]
    assert first == {"run": "b1", "block": 1, "arm": "haiku-off", "answers": 13, "refused": 0, "cut_off": 0,
                     "failed_requests": 3, "gave_up": 1}


# Refusals


def test_an_arm_that_is_refused_too_often_stops_the_run_at_once(bench):
    turns = iter(["refusal"])
    bench.server.stop_reason = lambda params: next(turns, "end_turn")
    with pytest.raises(NeedsAttention, match="more often than on 2% of a block of b1: haiku-off on 1 of 8 in block 1"):
        bench.runner().run_batches("b1")
    assert len(sent(bench)) == 8  # the first chunk, which goes alone. The rest of the block was not bought
    with pytest.raises(NeedsAttention, match="Nothing more is sent"):
        bench.runner().run_batches("b1")  # a restart does not get around it
    assert len(sent(bench)) == 8
    bench.config = replace(bench.config, batch={**bench.config.batch, "max_refused_share": 0.08})
    assert bench.runner().run_batches("b1") and len(sent(bench)) == B1_REQUESTS


def test_what_is_out_is_collected_before_refusals_stop_the_run(bench):
    """Two arms are refused in block 2 while other batches are still being worked on."""
    models = {"claude-sonnet-5-6", "claude-opus-5-6"}
    block = {s.custom_id: s.block for s in specs(bench)}
    bench.server.polls_needed = 3
    bench.server.stop_reason = lambda params: "refusal" if (
        params["model"] in models and len(sent(bench)) > 6 * 14 + 8) else "end_turn"
    with pytest.raises(NeedsAttention) as stopped:
        bench.runner().run_batches("b1")
    for arm in ("sonnet-low", "sonnet-med", "opus-xhigh"):
        assert f"{arm} on " in str(stopped.value)
    assert "haiku" not in str(stopped.value) and "block 1" not in str(stopped.value)
    after = bench.runner()
    assert not after.ledger.in_flight and after.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert {block[c] for c in sent(bench)} == {1, 2}


def test_a_few_refusals_are_counted_and_the_run_goes_on(bench):
    bench.config = replace(bench.config, runs={**bench.config.runs, "b1": replace(
        bench.config.runs["b1"], tasks={"mmlu_pro": 40, "livecodebench": 30},
        block={"mmlu_pro": 20, "livecodebench": 30})})
    turns = iter(["refusal"])
    bench.server.stop_reason = lambda params: next(turns, "end_turn")
    assert bench.runner().run_batches("b1")  # 1 of 50 is exactly 2%
    table = "\n".join(block_lines(bench.runner(), "b1"))
    assert "      1  haiku-off          50        1        0" in table


# Two gates


def test_each_gate_has_its_own_cap_and_a_finished_gate_sends_nothing(tmp_path):
    old = Bench(tmp_path, gate="2A")
    assert old.runner().run_batches("p3")
    new = Bench(tmp_path, cap=70.0, gate="2B")
    with pytest.raises(NeedsAttention, match="run p1 belongs to gate 2A"):
        new.runner().run_batches("p1")
    with pytest.raises(NeedsAttention, match="run smoke belongs to gate 2A"):
        new.runner().run_single("smoke")
    assert not new.server.calls and new.runner().ledger.actual_usd == 0
    assert new.runner().run_batches("b1", last_block=1)
    page = "\n".join(status_lines(new.config, [old.runner(), new.runner()], key=True, docker="29", free_gb=9))
    assert "gate             2A, finished" in page and "gate             2B\n" in page
    assert f"spent            ${old.server.billed:.4f} of the $25.00 cap" in page
    assert f"spent            ${new.server.billed:.4f} of the $70.00 cap" in page
    assert re.search(r"^b1 +306 +84 ", page, re.M) and len(re.findall(r"^p1 ", page, re.M)) == 1


def test_a_new_gate_prices_its_runs_from_the_answers_of_the_last_one(tmp_path):
    old = Bench(tmp_path, gate="2A")
    old.server.output_tokens = lambda params: 300
    old.runner().run_batches("p1")
    groups = {(g.arm, g.family): g.projection for g in Bench(tmp_path, 70.0, "2B").runner().plan("b1") if g.block == 1}
    assert groups["opus-xhigh", "mmlu_pro"].output_tokens == 450
    assert groups["opus-xhigh", "mmlu_pro"].basis == "measured mean of 128 x 1.5"
    assert groups["haiku-high", "mmlu_pro"].basis == "guess"  # nobody has asked the new arm yet


def test_the_new_arm_is_asked_again_only_after_its_first_answers(bench):
    assert bench.runner().run_batches("b0")
    batches = [Counter(r["custom_id"][-2:] for r in b["requests"]) for b in bench.server.batches.values()]
    assert batches == [Counter(s0=128), Counter(s0=88), Counter(s1=128)]
    assert all(c.startswith("b0-haiku-high-") for c in bench.server.sent_ids())


# Asking again with more room


def test_only_cut_off_answers_are_asked_again_and_with_the_larger_limit(bench):
    with pytest.raises(NeedsAttention, match="asks again what b1 left cut off"):
        bench.runner().run_batches("b4")
    long = {"claude-haiku-5-5": iter([True] * 5), "claude-opus-5-6": iter([True])}
    bench.server.stop_reason = lambda params: "max_tokens" if next(
        long.get(params["model"], iter(())), False) else "end_turn"
    bench.server.output_tokens = lambda params: 100 if params["max_tokens"] < 64_000 else 30_000
    assert bench.runner().run_batches("b1")
    cut = sum(c["cut_off"] for c in bench.runner().block_counts("b1"))
    page = "\n".join(plan_lines(bench.config, bench.runner(), "b4"))
    assert cut == 6 and "requests         6" in page and " 40000 " in page
    before = {k: len(v) for k, v in bench.runner().measured_output("b1").items()}
    assert bench.runner().run_batches("b4")
    again = [r for b in bench.server.batches.values() for r in b["requests"] if r["custom_id"].startswith("b4-")]
    assert len(again) == 6 and {r["params"]["max_tokens"] for r in again} == {64_000}
    first = {r["custom_id"]: r["params"] for b in bench.server.batches.values() for r in b["requests"]}
    for r in again:
        asked = first[r["custom_id"].replace("b4-", "b1-")]
        assert {**asked, "max_tokens": 64_000} == r["params"]  # the same question, and nothing else is different
    # The long answers price only their own run.
    assert {k: len(v) for k, v in bench.runner().measured_output("b1").items()} == before
    assert {t for v in bench.runner().measured_output("b4").values() for t in v} == {30_000}


# What the rest should cost


def test_the_rest_of_the_gate_is_priced_at_the_measured_means(bench):
    bench.server.output_tokens = lambda params: 1000
    bench.runner().run_batches("b0")
    bench.runner().run_batches("b1", last_block=1)
    runner = bench.runner()
    one_block = bench.server.billed - sum(
        s.closed.usd for s in runner.ledger.chunks.values() if s.estimate.run == "b0")
    rest = rest_of_gate(runner)
    # Every fake answer costs the same on every task of an arm, up to the length of the made-up prompt.
    assert rest["b0"] == 0 and rest["b4"] == 0 and rest["b1"] == pytest.approx(one_block * 37 / 14, rel=0.02)
    assert rest["b2"] == pytest.approx(one_block * 8 / 14, rel=0.02)
    assert rest_of_gate(runner, multiplier=1.5)["b1"] > 1.3 * rest["b1"]
    assert f"of the ${bench.cap:.2f} cap" in rest_lines(runner)[-1]


def test_cut_off_answers_are_scaled_up_to_the_whole_run(bench):
    turns = iter([True, True])
    bench.server.stop_reason = lambda params: "max_tokens" if next(turns, False) else "end_turn"
    bench.runner().run_batches("b1", last_block=1)
    runner = bench.runner()
    (arm, family), = {(s.arm, s.family) for s in runner.specs("b4")}
    tasks, answered = (30, 8) if family == "mmlu_pro" else (21, 6)
    chars = [len(bench.prompts[s.task_id]) for s in specs(bench) if (s.arm, s.family) == (arm, family)]
    price = runner.projector("b4", 1.0).project(arm, family, [sum(chars) / len(chars)], batch=True).usd
    assert rest_of_gate(runner)["b4"] == pytest.approx(2 * tasks / answered * price)


def test_the_stop_rule_keeps_the_largest_multiple_of_250_that_fits(tmp_path, monkeypatch):
    from tollgate.live import stop_rule as module

    monkeypatch.setattr(module, "STEP", 5)  # the rule itself, on 30 tasks and not on 1,500
    bench = Bench(tmp_path, cap=70.0, gate="2B")
    bench.server.output_tokens = lambda params: 1000
    bench.runner().run_batches("b1", last_block=1)
    found = stop_rule(bench.runner())
    assert found["mmlu_pro_kept"] == found["mmlu_pro_planned"] == 30
    assert found["total_usd"] == found["total_at_the_kept_size_usd"] < found["total_with_the_safety_factor_usd"]

    runner = bench.runner()
    spent = runner.ledger.actual_usd
    for kept in (25, 20, 10):
        runner.ledger.cap = spent + sum(rest_of_gate(runner, kept).values()) + 1e-6
        found = stop_rule(runner)
        assert found["mmlu_pro_kept"] == kept and found["total_at_the_kept_size_usd"] <= found["cap_usd"]
    dropped = rest_of_gate(runner)["b1"] - rest_of_gate(runner, 25)["b1"]
    projector = runner.projector("b1", 1.0)
    last = [s for s in specs(bench) if s.family == "mmlu_pro" and int(s.task_id.split("e")[-1]) >= 25]
    assert len(last) == 30 and dropped == pytest.approx(sum(projector.project(
        s.arm, s.family, [len(bench.prompts[s.task_id])], batch=True).usd for s in last))
    runner.ledger.cap = spent
    with pytest.raises(ValueError, match="no multiple of 5"):
        stop_rule(runner)


# The committed tables


def test_each_gate_exports_its_own_answers_and_the_side_check_stays_apart(tmp_path, monkeypatch):
    def container(folder, limit):
        job = json.loads((folder / "input.json").read_text())
        graded = [{"answer_id": a["answer_id"], "passed": True, "tests_run": 1, "code_chars": 3, "error_code": None,
                   "error": "", "solution_seconds": 0.1} for a in job["answers"]]
        (folder / "output.json").write_text(json.dumps({"seconds": 0.1, "graded": graded}))

    old, new = Bench(tmp_path / "live", gate="2A"), Bench(tmp_path / "live", cap=70.0, gate="2B")
    monkeypatch.setattr(export, "bank_table", lambda ids: old.manifest)
    old.runner().run_batches("p3")
    assert new.runner().run_batches("b0")
    turns = iter([True, True, True])
    new.server.stop_reason = lambda params: "max_tokens" if next(turns, False) else "end_turn"
    answers = {t: {"answer": "B", "labels": "ABCD"} for t in new.manifest["task_id"]}

    def grade_and_export(b):
        store = Store(b.gate, b.folder)
        grade_all(b.config, store, answers, container=container, sample_of=lambda task: ("{}", 1), say=lambda s: None)
        return {f.stem: f.read_text() for f in export.export(b.config, store, b.manifest, tmp_path / b.gate)}

    pilot = grade_and_export(old)
    for run in ("b1", "b2", "b4"):
        assert new.runner().run_batches(run)
    tables = grade_and_export(new)
    assert set(tables) == {"eval_scores", "eval_spend", "eval_plans", "eval_token_limit"}
    assert grade_and_export(old) == pilot  # the finished gate's tables do not notice the new one

    def runs(name):
        return Counter(line.split(",")[3] for line in tables[name].splitlines()[1:])

    assert runs("eval_scores") == {"b0": 344, "b1": B1_REQUESTS, "b2": 6 * 8}
    assert runs("eval_token_limit") == {"b4": 3}
    assert tables["eval_scores"].splitlines()[0] == pilot["pilot_scores"].splitlines()[0]
    assert "Question about" not in "".join(tables.values()) and "the answer is" not in "".join(tables.values())
