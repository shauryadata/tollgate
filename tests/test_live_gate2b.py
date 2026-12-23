"""What Gate 2B adds to the harness: blocks, first chunks, wordings, asking again with more room, and the stop rule."""

import json
import re
from collections import Counter
from dataclasses import replace

import httpx2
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

# 30 and 21 tasks on five arms. b1 has the first 6 coding tasks of each already.
C1_REQUESTS = 5 * (30 + 21 - 6)
FIRST_BLOCK = 5 * 8
DEAR = ("sonnet-low", "sonnet-med", "opus-xhigh")


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path, cap=70.0, gate="2B")


def sent(bench, run="c1"):
    return [c for c in bench.server.sent_ids() if c.startswith(run + "-")]


def specs(bench, run="c1"):
    return run_specs(bench.config, run, bench.manifest)


def with_batch(bench, **changes):
    bench.config = replace(bench.config, batch={**bench.config.batch, **changes})


def with_run(bench, run, **changes):
    bench.config = replace(bench.config, runs={**bench.config.runs, run: replace(bench.config.runs[run], **changes)})


def hire(bench, *arms):
    """Take arms back that the real config has retired."""
    bench.config = replace(bench.config, arms={k: replace(a, retired=None) if k in arms else a
                                               for k, a in bench.config.arms.items()})


def open_probe(bench):
    """The probe as it was sent on Dec 23. The config has closed it since, and retired one of its arms."""
    hire(bench, "haiku-low")
    with_run(bench, "cprobe", closed=None)


def first_calibration(bench, **changes):
    """c0 as it started, with a sixth arm that is the only one to answer coding tasks."""
    hire(bench, "haiku-low")
    with_run(bench, "c0", **{"arms": ("haiku-low", *bench.config.runs["c0"].arms), "tasks": {
        "mmlu_pro": 128, "livecodebench": 88}, "only": {"livecodebench": ["haiku-low"]}, **changes})


def batches(bench):
    """Each batch in the order it was made: what it is about, and how many requests it holds."""
    about = {s.custom_id: s for run in ("cprobe", "c0", "c1", "c2") for s in specs(bench, run)}
    return [(about[b["requests"][0]["custom_id"]], len(b["requests"])) for b in bench.server.batches.values()]


def old_answers(tmp_path):
    """b1 as it was sent before Dec 23."""
    old = Bench(tmp_path, cap=70.0, gate="2B", old=True)
    assert old.runner().run_batches("b1")
    return old


# Blocks


def test_blocks_are_the_next_tasks_of_each_family_on_every_arm(bench):
    wanted = specs(bench)
    assert len(wanted) == C1_REQUESTS and len({s.custom_id for s in wanted}) == C1_REQUESTS
    sizes = Counter((s.block, s.arm, s.family) for s in wanted)
    for arm in bench.config.runs["c1"].arms:
        assert [sizes[b, arm, "mmlu_pro"] for b in (1, 2, 3, 4)] == [8, 8, 8, 6]
        assert [sizes[b, arm, "livecodebench"] for b in (1, 2, 3, 4)] == [0, 6, 6, 3]  # b1 has the first 6
    tasks = bench.manifest.set_index("task_id")
    assert set(tasks.loc[[s.task_id for s in wanted], "split"]) == {"eval"}
    for arm in ("haiku-med", "opus-xhigh"):  # block after block walks through the manifest in its own order
        order = [tasks.at[s.task_id, "order"] for s in wanted if (s.arm, s.family) == (arm, "mmlu_pro")]
        assert order == list(range(30))


def test_the_old_and_the_new_run_never_ask_the_same_thing_twice(bench):
    old, new = specs(bench, "b1"), specs(bench)
    assert not {s.question for s in old} & {s.question for s in new}
    # The multiple-choice tasks of b1 are asked again, because its answers belong to another wording.
    again = {(s.arm, s.task_id) for s in old} & {(s.arm, s.task_id) for s in new}  # on the five arms that stayed
    assert len(again) == 5 * 8 and all("mmlu_pro" in task for _, task in again)
    assert {(s.family, s.prompt) for s in new} == {("mmlu_pro", "answer_only"), ("livecodebench", "bank")}


def test_a_block_ends_before_the_next_one_is_sent(bench):
    bench.server.polls_needed = 3
    assert bench.runner().run_batches("c1")
    block = {s.custom_id: s.block for s in specs(bench)}
    made = [sorted({block[r["custom_id"]] for r in b["requests"]}) for b in bench.server.batches.values()]
    assert all(len(b) == 1 for b in made) and made == sorted(made)  # never two blocks in one batch
    calls = [c for c in bench.server.calls if c[0] == "POST" or c[1].endswith("/results")]
    open_batches, numbers, current = 0, iter([b[0] for b in made]), 0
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
    assert bench.runner().run_batches("c1", last_block=2)
    block = {s.custom_id: s.block for s in specs(bench)}
    assert {block[c] for c in sent(bench)} == {1, 2} and len(sent(bench)) == FIRST_BLOCK + 5 * 14
    before = len(bench.server.batches)
    assert bench.runner().run_batches("c1", last_block=2) and len(bench.server.batches) == before
    assert bench.runner().run_batches("c1")
    assert Counter(sent(bench)) == Counter(list(block))


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("part, method", STEPS)
def test_a_crash_inside_a_block_never_buys_an_answer_twice(bench, part, method, when):
    with_batch(bench, first_chunk=3)
    runner = bench.runner()
    target, count = getattr(runner, part), [0]
    real = getattr(target, method)

    def crashing(*args, **kwargs):
        count[0] += 1
        if count[0] == 18 and when == "before":  # inside the second block
            raise Crash
        value = real(*args, **kwargs)
        if count[0] == 18:
            raise Crash
        return value

    setattr(target, method, crashing)
    with pytest.raises(Crash):
        runner.run_batches("c1")
    assert bench.runner().run_batches("c1")
    assert Counter(sent(bench)) == Counter(s.custom_id for s in specs(bench))
    after = bench.runner().ledger
    assert after.actual_usd == pytest.approx(bench.server.billed, rel=1e-12) and not after.in_flight


def test_requests_that_keep_failing_are_given_up_and_do_not_hold_the_next_block_back(bench):
    bad = specs(bench)[0].custom_id
    bench.server.outcome = lambda custom_id, params: "errored:api_error" if custom_id == bad else "succeeded"
    assert bench.runner().run_batches("c1")
    assert Counter(sent(bench))[bad] == 3 and bench.runner().gave_up("c1") == [bad]
    first = bench.runner().block_counts("c1")[0]
    assert first == {"run": "c1", "block": 1, "arm": "haiku-med", "answers": 7, "refused": 0, "cut_off": 0,
                     "failed_requests": 3, "gave_up": 1}


# First chunks


def test_the_rest_of_a_group_waits_for_its_small_first_chunk(bench):
    with_batch(bench, first_chunk=3)
    bench.server.polls_needed = 3
    assert bench.runner().run_batches("c1", last_block=2)
    seen, events, made = Counter(), iter(bench.server.calls), iter(batches(bench))
    back, order = set(), list(bench.server.batches)
    for method, where in events:
        if (method, where) == ("POST", "/v1/messages/batches"):
            s, size = next(made)
            key = s.block, s.arm, s.family
            seen[key] += 1
            assert size <= 3 if seen[key] == 1 else key in back, f"{key} went on before its first chunk was back"
        elif where.endswith("/results"):
            s, _ = batches(bench)[order.index(where.split("/")[-2])]
            back.add((s.block, s.arm, s.family))
    assert set(seen.values()) == {2} and len(seen) == 5 + 10  # each group: 3 first, then the other 5 or 3


def test_first_chunks_can_be_told_to_go_alone(bench):
    """The calibration sends them one at a time, with nothing else out."""
    with_batch(bench, first_chunk=5)
    first_calibration(bench, tasks={"mmlu_pro": 12, "livecodebench": 9}, repeat={"mmlu_pro": 12})
    bench.server.polls_needed = 4
    assert bench.runner().run_batches("c0")
    out, most_out, made = 0, [], batches(bench)
    for method, where in bench.server.calls:
        if (method, where) == ("POST", "/v1/messages/batches"):
            out += 1
            most_out.append(out)
        elif where.endswith("/results"):
            out -= 1
    assert most_out[:7] == [1] * 7 and max(most_out[7:]) == 7  # then all the rest at once
    firsts = [((s.arm, s.family), size) for s, size in made[:7]]
    assert {k for k, _ in firsts} == {("haiku-low", "livecodebench"),
                                      *((a, "mmlu_pro") for a in bench.config.runs["c0"].arms)}
    assert {n for _, n in firsts} == {5} and {s.sample_index for s, _ in made[:14]} == {0}
    assert Counter(sent(bench, "c0")) == Counter(s.custom_id for s in specs(bench, "c0"))


def test_a_first_chunk_whose_requests_all_failed_tells_nothing(bench):
    """It is sent again before the rest goes, because no answer says yet whether the arm refuses."""
    with_batch(bench, first_chunk=3)
    failed = set()

    def outcome(custom_id, params):
        if custom_id.startswith("c1-opus") and len(failed) < 3:
            failed.add(custom_id)
            return "errored:overloaded_error"
        return "succeeded"

    bench.server.outcome = outcome
    assert bench.runner().run_batches("c1", last_block=1)
    assert [n for s, n in batches(bench) if s.arm == "opus-xhigh"] == [3, 3, 5]


# Refusals


def refuse(bench, turns, models=None):
    """The next answers of these models are refused, as many as `turns` says."""
    left = iter([True] * turns)
    bench.server.stop_reason = lambda params: "refusal" if (
        models is None or params["model"] in models) and next(left, False) else "end_turn"


def test_two_refusals_in_a_first_chunk_stop_the_arm_and_the_run(bench):
    with_batch(bench, first_chunk=4)
    refuse(bench, 2, {"claude-opus-5-6"})
    with pytest.raises(NeedsAttention, match=r"more often than on 2% in c1: 2 of 4 in c1-opus-xhigh-mmlu-00"):
        bench.runner().run_batches("c1")
    assert [n for s, n in batches(bench) if s.arm == "opus-xhigh"] == [4]  # the other 4 of its block were not bought
    before = len(sent(bench))
    with pytest.raises(NeedsAttention, match="Nothing more is sent"):
        bench.runner().run_batches("c1")  # a restart does not get around it
    assert len(sent(bench)) == before
    after = bench.runner().ledger
    assert not after.in_flight and after.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)


def test_one_refusal_alone_does_not_stop_a_run_however_small_the_chunk(bench):
    with_batch(bench, first_chunk=4)
    refuse(bench, 1)
    assert bench.runner().run_batches("c1") and len(sent(bench)) == C1_REQUESTS
    table = "\n".join(block_lines(bench.runner(), "c1"))
    assert "      1  haiku-med           8        1        0" in table


@pytest.mark.parametrize("refused, stops", [(2, False), (3, True)])
def test_a_large_chunk_may_hold_two_percent_and_not_more(bench, refused, stops):
    with_run(bench, "c0", arms=("haiku-med",), tasks={"mmlu_pro": 120}, repeat=None)
    with_batch(bench, first_chunk=20)
    count = iter(range(200))
    bench.server.stop_reason = lambda params: "refusal" if 20 <= next(count) < 20 + refused else "end_turn"
    if stops:
        with pytest.raises(NeedsAttention, match="3 of 100 in c0-haiku-med-mmlu-01"):
            bench.runner().run_batches("c0")
    else:
        assert bench.runner().run_batches("c0")


def test_an_arm_that_is_refused_a_little_in_every_chunk_is_stopped_by_its_block(bench):
    """One refusal per chunk passes the rule for chunks. Together they are too many for the block."""
    with_batch(bench, first_chunk=3)
    seen = Counter()

    def stop_reason(params):
        model = params["model"]
        seen[model] += 1
        return "refusal" if model == "claude-opus-5-6" and seen[model] in (1, 4) else "end_turn"

    bench.server.stop_reason = stop_reason
    with pytest.raises(NeedsAttention, match="in c1: opus-xhigh on 2 of 8 in block 1"):
        bench.runner().run_batches("c1")


def test_what_is_out_is_collected_before_refusals_stop_the_run(bench):
    """Three arms are refused in block 2 while other batches are still being worked on."""
    block = {s.custom_id: s.block for s in specs(bench)}
    bench.server.polls_needed = 3
    bench.server.stop_reason = lambda params: "refusal" if (
        params["model"] != "claude-haiku-5-5" and len(sent(bench)) > FIRST_BLOCK + 8) else "end_turn"
    with pytest.raises(NeedsAttention) as stopped:
        bench.runner().run_batches("c1")
    for arm in DEAR:
        assert f"{arm} on " in str(stopped.value)
    assert "haiku" not in str(stopped.value) and "block 1" not in str(stopped.value)
    after = bench.runner()
    assert not after.ledger.in_flight and after.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert {block[c] for c in sent(bench)} == {1, 2}


def test_an_arm_that_is_dropped_from_the_run_no_longer_holds_it_back(bench):
    """The rule for haiku-low in the calibration: too many refusals on coding, and the other five arms go on."""
    dropped = bench.config
    first_calibration(bench)
    bench.server.stop_reason = lambda params: "refusal" if (
        params["model"], params["output_config"]["effort"], params["max_tokens"]) == (
        "claude-haiku-5-5", "low", 20_000) else "end_turn"
    with pytest.raises(NeedsAttention, match="50 of 50 in c0-haiku-low-code-00"):
        bench.runner().run_batches("c0")
    before, bench.config = len(sent(bench, "c0")), dropped
    assert bench.runner().run_batches("c0") and not bench.runner().plan("c0")
    ids = sent(bench, "c0")
    assert len(ids) == len(set(ids)) and not [c for c in ids[before:] if "haiku-low" in c]
    assert {s.custom_id for s in specs(bench, "c0")} < set(ids)


def test_the_probe_stops_at_its_first_refusal(bench):
    open_probe(bench)
    turns = iter([False] * 12 + [True])
    bench.server.stop_reason = lambda params: "refusal" if next(turns, False) else "end_turn"
    with pytest.raises(NeedsAttention, match=r"c0?probe-haiku-med-\d{6}-s0 was refused in cprobe. Nothing more"):
        bench.runner().run_single("cprobe")
    assert len(bench.server.bodies) == 13
    with pytest.raises(NeedsAttention, match="was refused in cprobe"):
        bench.runner().run_single("cprobe")
    assert len(bench.server.bodies) == 13


def test_the_probe_takes_the_first_task_of_each_named_subset(bench):
    open_probe(bench)
    bench.runner().run_single("cprobe")
    bodies, tasks = bench.server.bodies, bench.manifest.set_index("task_id")
    assert len(bodies) == 70 and not bench.server.batches
    mine = [s for s in specs(bench, "cprobe") if s.arm == "haiku-low"]
    choice = [s.task_id for s in mine if s.family == "mmlu_pro"]
    assert sorted(tasks.loc[choice, "subset"]) == sorted(bench.config.runs["cprobe"].pick["mmlu_pro"])
    assert tasks.loc[choice, "order"].tolist() == list(range(10)) and set(tasks.loc[choice, "split"]) == {"cal"}
    code = Counter(tasks.loc[[s.task_id for s in mine if s.family == "livecodebench"], "subset"])
    assert code == {"hard": 5, "medium": 3, "easy": 2}
    long = [b for b in bodies if b["max_tokens"] == 20_000]
    assert len(long) == 10 and {(b["model"], b["output_config"]["effort"]) for b in long} == {
        ("claude-haiku-5-5", "low")}
    assert all(b["messages"][0]["content"].startswith("Short question") for b in bodies if b not in long)


# Disk


@pytest.mark.parametrize("batches_before_it_is_full", [3, 5])
def test_a_full_disk_stops_the_run_cleanly_and_the_same_command_goes_on(bench, monkeypatch, batches_before_it_is_full):
    """In the middle of block 1, and between block 1 and block 2. What is out is collected and charged first."""
    bench.server.polls_needed = 3
    with monkeypatch.context() as m:
        m.setattr(Store, "free_bytes", lambda self: 9e9 if len(bench.server.batches) < batches_before_it_is_full
                  else 2.9e9)
        with pytest.raises(NeedsAttention, match="only 2.9 GB is free and 3 GB is needed"):
            bench.runner().run_batches("c1")
    assert len(bench.server.batches) == batches_before_it_is_full
    after = bench.runner()
    assert not after.ledger.in_flight and after.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert {s.block for s in specs(bench) if s.custom_id in sent(bench)} == {1}
    assert bench.runner().run_batches("c1")
    assert Counter(sent(bench)) == Counter(s.custom_id for s in specs(bench))


def test_a_spending_limit_in_the_console_stops_the_run_cleanly_and_the_same_command_goes_on(bench):
    """It happened on Dec 23. The API makes no more batches, and some that are out come back rejected and unbilled."""
    with_batch(bench, first_chunk=3)
    bench.server.polls_needed = 3
    create, asked = bench.server._create_batch, []

    def limited(body, request):
        if len(bench.server.batches) < 8:
            return create(body, request)
        asked.append(len(body["requests"]))
        return httpx2.Response(400, json={"type": "error", "error": {
            "type": "invalid_request_error", "message": "You have reached your specified workspace API usage limits."}})

    bench.server._create_batch = limited
    bench.server.outcome = lambda custom_id, params: "errored:invalid_request_error" if asked else "succeeded"
    with pytest.raises(NeedsAttention, match="You have reached your specified workspace API usage limits"):
        bench.runner().run_batches("c1")
    after = bench.runner()
    assert not after.ledger.in_flight and after.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert len(asked) == 1  # one refusal is enough to know
    rejected = sum(c["failed_requests"] for c in after.block_counts("c1"))
    assert rejected and after.progress("c1")["answered"] == len(sent(bench)) - rejected

    bench.server._create_batch, bench.server.outcome = create, lambda custom_id, params: "succeeded"
    assert bench.runner().run_batches("c1")
    p = bench.runner().progress("c1")
    assert (p["answered"], p["left"], p["gave_up"]) == (C1_REQUESTS, 0, 0)
    assert len(sent(bench)) == C1_REQUESTS + rejected  # what was rejected is sent once more, and nothing else is


def test_a_dry_run_says_how_much_disk_is_free(bench, monkeypatch):
    monkeypatch.setattr(Store, "free_bytes", lambda self: 5.44e9)
    assert "free disk        5.4 GB, and nothing is sent below 3 GB" in plan_lines(bench.config, bench.runner(), "c1")


# What is never sent


def test_a_closed_run_a_retired_arm_and_the_old_prompt_send_nothing(bench):
    for call in (lambda r: r.run_batches("b1"), lambda r: r.run_batches("b0"), lambda r: r.run_single("bsmoke"),
                 lambda r: r.run_single("cprobe")):
        with pytest.raises(NeedsAttention, match="is closed since 2026-12-23"):
            call(bench.runner())
    # Even if somebody opens the run again, the last look before sending says no.
    with_run(bench, "b1", closed=None, arms=("haiku-med",))
    with pytest.raises(NeedsAttention, match="the bank prompt of mmlu_pro is never sent again"):
        bench.runner().run_batches("b1")
    with_run(bench, "b1", arms=("haiku-off",), tasks={"livecodebench": 6})
    with pytest.raises(NeedsAttention, match="haiku-off is retired"):
        bench.runner().run_batches("b1")
    with_run(bench, "bsmoke", closed=None)
    with pytest.raises(NeedsAttention, match="never sent again"):
        bench.runner().run_single("bsmoke")
    assert not [c for c in bench.server.calls if c[0] == "POST"] and not bench.runner().ledger.chunks


def test_no_request_of_an_open_run_asks_to_see_thinking_or_reasoning(bench):
    for run in ("c0", "c1", "c2"):
        assert bench.runner().run_batches(run)
    open_probe(bench)
    bench.runner().run_single("cprobe")
    asked = [r["params"] for b in bench.server.batches.values() for r in b["requests"]] + bench.server.bodies
    assert all(set(p) == {"model", "max_tokens", "messages", "output_config"} for p in asked)  # no `thinking` at all
    texts = {p["messages"][0]["content"] for p in asked}
    assert not any(t.startswith("Question about mmlu") for t in texts)


# Two gates, two wordings


def test_each_gate_has_its_own_cap_and_a_finished_gate_sends_nothing(tmp_path):
    old = Bench(tmp_path, gate="2A")
    assert old.runner().run_batches("p3")
    new = Bench(tmp_path, cap=70.0, gate="2B")
    with pytest.raises(NeedsAttention, match="run p1 belongs to gate 2A"):
        new.runner().run_batches("p1")
    with pytest.raises(NeedsAttention, match="run smoke belongs to gate 2A"):
        new.runner().run_single("smoke")
    assert not new.server.calls and new.runner().ledger.actual_usd == 0
    assert new.runner().run_batches("c1", last_block=1)
    page = "\n".join(status_lines(new.config, [old.runner(), new.runner()], key=True, docker="29", free_gb=9))
    assert "gate             2A, finished" in page and "gate             2B\n" in page
    assert f"spent            ${old.server.billed:.4f} of the $25.00 cap" in page
    assert f"spent            ${new.server.billed:.4f} of the $70.00 cap" in page
    assert re.search(rf"^c1 +{C1_REQUESTS} +{FIRST_BLOCK} ", page, re.M) and len(re.findall(r"^p1 ", page, re.M)) == 1
    assert re.search(r"^b1 .* closed$", page, re.M) and not re.search(r"^c1 .* closed$", page, re.M)


def test_a_new_gate_prices_its_runs_from_answers_to_the_same_prompt_only(tmp_path):
    old = Bench(tmp_path, gate="2A")
    old.server.output_tokens = lambda params: 300
    old.runner().run_batches("p1")
    new = Bench(tmp_path, 70.0, "2B")
    groups = {(g.arm, g.family): g.projection for g in new.runner().plan("c1") if g.block == 2}
    assert groups["opus-xhigh", "livecodebench"].output_tokens == 450
    assert groups["opus-xhigh", "livecodebench"].basis == "measured mean of 88 x 1.5"
    # The new wording has no answers yet, however often the old one was answered.
    assert {groups[a, "mmlu_pro"].basis for a in new.config.runs["c1"].arms} == {"guess"}
    assert groups["haiku-high", "livecodebench"].basis == "guess"  # this arm was not in Gate 2A
    open_probe(new)
    new.server.output_tokens = lambda params: 80
    new.runner().run_single("cprobe")
    groups = {(g.arm, g.family): g.projection for g in new.runner().plan("c1") if g.block == 2}
    assert groups["opus-xhigh", "mmlu_pro"].basis == "measured mean of 10 x 1.5"
    assert groups["opus-xhigh", "mmlu_pro"].output_tokens == 120


# Asking again with more room


def test_only_cut_off_answers_are_asked_again_and_with_the_larger_limit(tmp_path):
    """From b1 only the coding answers count, and only those of arms that are still in the menu."""
    old = Bench(tmp_path, cap=70.0, gate="2B", old=True)
    cut_in_b1 = {("haiku-off", "mmlu_pro"), ("haiku-off", "livecodebench"), ("haiku-med", "mmlu_pro"),
                 ("haiku-med", "livecodebench")}
    level = {"disabled": "haiku-off", "medium": "haiku-med"}

    def once(params):
        arm = level.get((params.get("thinking") or {}).get("type") or params["output_config"]["effort"])
        family = "mmlu_pro" if params["max_tokens"] == 8000 else "livecodebench"
        if "haiku" in params["model"] and (arm, family) in cut_in_b1:
            cut_in_b1.remove((arm, family))
            return "max_tokens"
        return "end_turn"

    old.server.stop_reason = once
    assert old.runner().run_batches("b1") and not cut_in_b1
    bench = Bench(tmp_path, cap=70.0, gate="2B")
    bench.server.clock = old.server.clock
    with pytest.raises(NeedsAttention, match="asks again what c1 left cut off"):
        bench.runner().run_batches("c4")
    long = {"claude-haiku-5-5": iter([True] * 5), "claude-opus-5-6": iter([True])}
    bench.server.stop_reason = lambda params: "max_tokens" if next(
        long.get(params["model"], iter(())), False) else "end_turn"
    bench.server.output_tokens = lambda params: 100 if params["max_tokens"] < 64_000 else 30_000
    bench.server.batches = dict(old.server.batches)
    assert bench.runner().run_batches("c1")
    cut = sum(c["cut_off"] for c in bench.runner().block_counts("c1"))
    page = "\n".join(plan_lines(bench.config, bench.runner(), "c4"))
    assert cut == 6 and "requests         7" in page and " 40000 " in page
    before = {k: len(v) for k, v in bench.runner().measured_output("c1").items()}
    assert bench.runner().run_batches("c4")
    first = {r["custom_id"]: r["params"] for b in bench.server.batches.values() for r in b["requests"]}
    again = {c.removeprefix("c4-"): p for c, p in first.items() if c.startswith("c4-")}
    assert len(again) == 7 and {p["max_tokens"] for p in again.values()} == {64_000}
    from_b1 = [c for c in again if f"c1-{c}" not in first]
    assert len(from_b1) == 1 and from_b1[0].startswith("haiku-med-")
    for c, asked in again.items():
        # The same question, and nothing else is different.
        assert {**first.get(f"c1-{c}", first.get(f"b1-{c}")), "max_tokens": 64_000} == asked
    # The long answers price only their own run.
    assert {k: len(v) for k, v in bench.runner().measured_output("c1").items()} == before
    assert {t for v in bench.runner().measured_output("c4").values() for t in v} == {30_000}


# What the rest should cost


def test_the_rest_of_the_gate_is_priced_at_the_measured_means(tmp_path):
    old = old_answers(tmp_path)
    bench = Bench(tmp_path, cap=70.0, gate="2B")
    bench.server.batches, bench.server.clock = dict(old.server.batches), old.server.clock
    bench.runner().run_batches("c0")
    bench.runner().run_batches("c1", last_block=2)
    runner = bench.runner()
    spent = Counter()
    block = {s.custom_id: s.block for s in specs(bench)}
    for chunk, s in runner.ledger.chunks.items():
        if s.estimate.run == "c1" and block[runner.store.requests(chunk)[0]["custom_id"]] == 2:
            spent[s.estimate.family] += s.closed.usd
    rest = rest_of_gate(runner)
    assert set(rest) == {"c0", "c1", "c2", "c4"} and rest["c0"] == rest["c4"] == 0
    # Every fake answer costs the same on every task of an arm, up to the length of the made-up prompt.
    assert rest["c1"] == pytest.approx(spent["mmlu_pro"] * 14 / 8 + spent["livecodebench"] * 9 / 6, rel=0.02)
    assert rest["c2"] == pytest.approx(spent["mmlu_pro"] * 5 / 8 + spent["livecodebench"] * 3 / 6, rel=0.02)
    assert rest_of_gate(runner, multiplier=1.5)["c1"] > 1.2 * rest["c1"]
    assert f"of the ${bench.cap:.2f} cap" in rest_lines(runner)[-1]


def test_cut_off_answers_are_expected_as_often_as_so_far(tmp_path):
    """b1's coding answers count for the rate, the calibration's answers too, and the old wording's do not."""
    old = Bench(tmp_path, cap=70.0, gate="2B", old=True)
    turns = {8000: iter([True] * 9), 20_000: iter([])}  # only answers to the old MMLU-Pro prompt are cut off
    old.server.stop_reason = lambda params: "max_tokens" if next(turns[params["max_tokens"]], False) else "end_turn"
    assert old.runner().run_batches("b1")
    bench = Bench(tmp_path, cap=70.0, gate="2B")
    bench.server.batches, bench.server.clock = dict(old.server.batches), old.server.clock
    assert rest_of_gate(bench.runner())["c4"] == 0
    counts = iter([True, True])
    bench.server.stop_reason = lambda params: "max_tokens" if params["model"] == "claude-opus-5-6" and next(
        counts, False) else "end_turn"
    assert bench.runner().run_batches("c0")
    runner = bench.runner()
    chars = [len(bench.prompts["answer_only"][s.task_id]) for s in specs(bench)
             if (s.arm, s.family) == ("opus-xhigh", "mmlu_pro")]
    price = runner.projector("c4", 1.0).project("opus-xhigh", "mmlu_pro", [sum(chars) / len(chars)], batch=True).usd
    assert not runner.specs("c4") and rest_of_gate(runner)["c4"] == pytest.approx(30 * 2 / 256 * price)
    # Once the main run has answers, those that were cut off are known and wait to be asked again.
    counts = iter([True])
    assert bench.runner().run_batches("c1", last_block=1)
    runner = bench.runner()
    assert len(runner.specs("c4")) == 1
    assert rest_of_gate(runner)["c4"] == pytest.approx((1 + 22 * 3 / 264) * price)


def test_the_stop_rule_keeps_the_largest_multiple_of_250_that_fits(tmp_path, monkeypatch):
    from tollgate.live import stop_rule as module

    monkeypatch.setattr(module, "STEP", 5)  # the rule itself, on 30 tasks and not on 4,000
    bench = Bench(tmp_path, cap=70.0, gate="2B")
    bench.server.output_tokens = lambda params: 1000
    bench.runner().run_batches("c1", last_block=1)
    found = stop_rule(bench.runner())
    assert found["mmlu_pro_kept"] == found["mmlu_pro_planned"] == 30
    assert found["total_usd"] == found["total_at_the_kept_size_usd"] < found["total_with_the_safety_factor_usd"]

    runner = bench.runner()
    spent = runner.ledger.actual_usd
    for kept in (25, 20, 10):
        runner.ledger.cap = spent + sum(rest_of_gate(runner, kept).values()) + 1e-6
        found = stop_rule(runner)
        assert found["mmlu_pro_kept"] == kept and found["total_at_the_kept_size_usd"] <= found["cap_usd"]
    dropped = rest_of_gate(runner)["c1"] - rest_of_gate(runner, 25)["c1"]
    projector = runner.projector("c1", 1.0)
    last = [s for s in specs(bench) if s.family == "mmlu_pro" and int(s.task_id.split("e")[-1]) >= 25]
    assert len(last) == 25 and dropped == pytest.approx(sum(projector.project(
        s.arm, s.family, [len(runner.text(s))], batch=True).usd for s in last))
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

    old, before = Bench(tmp_path / "live", gate="2A"), Bench(tmp_path / "live", cap=70.0, gate="2B", old=True)
    monkeypatch.setattr(export, "bank_table", lambda ids: old.manifest)
    old.runner().run_batches("p3")
    assert before.runner().run_batches("b0") and before.runner().run_batches("b1")
    new = Bench(tmp_path / "live", cap=70.0, gate="2B")
    new.server.batches, new.server.clock = dict(before.server.batches), before.server.clock
    turns = iter([True, True, True])
    new.server.stop_reason = lambda params: "max_tokens" if next(turns, False) else "end_turn"
    answers = {t: {"answer": "B", "labels": "ABCD"} for t in new.manifest["task_id"]}

    def grade_and_export(b):
        store = Store(b.gate, b.folder)
        grade_all(b.config, store, answers, container=container, sample_of=lambda task: ("{}", 1), say=lambda s: None)
        return {f.stem: f.read_text() for f in export.export(b.config, store, b.manifest, tmp_path / b.gate)}

    pilot = grade_and_export(old)
    for run in ("c1", "c2", "c4"):
        assert new.runner().run_batches(run)
    tables = grade_and_export(new)
    assert set(tables) == {"eval_scores", "eval_spend", "eval_plans", "eval_token_limit"}
    assert grade_and_export(old) == pilot  # the finished gate's tables do not notice the new one

    def column(name, number):
        return Counter(line.split(",")[number] for line in tables[name].splitlines()[1:])

    assert column("eval_scores", 3) == {"b0": 344, "b1": 6 * 14, "c1": C1_REQUESTS, "c2": 5 * 8}
    assert column("eval_token_limit", 3) == {"c4": 3}
    head = tables["eval_scores"].splitlines()[0]
    assert head == pilot["pilot_scores"].splitlines()[0] and head.split(",")[5] == "prompt"
    wordings = Counter((x[3], x[1], x[5]) for x in (line.split(",") for line in tables["eval_scores"].splitlines()[1:]))
    assert {k for k in wordings if k[1] == "mmlu_pro"} == {
        ("b0", "mmlu_pro", "bank"), ("b1", "mmlu_pro", "bank"), ("c1", "mmlu_pro", "answer_only"),
        ("c2", "mmlu_pro", "answer_only")}
    assert {k[2] for k in wordings if k[1] == "livecodebench"} == {"bank"}
    assert set(x.split(",")[5] for x in pilot["pilot_scores"].splitlines()[1:]) == {"bank"}
    text = "".join(tables.values())
    assert "uestion about" not in text and "the answer is" not in text
