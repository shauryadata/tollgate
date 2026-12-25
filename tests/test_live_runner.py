"""Request building, batches, resuming after a crash, and the synchronous runs, against a fake API."""

import gzip
import json
import re

import pytest
from live_fakes import KEY, Bench

from tollgate.live.build import Projector, request_params, run_specs
from tollgate.live.config import load_config
from tollgate.live.ledger import CapExceeded
from tollgate.live.runner import NeedsAttention
from tollgate.live.status import plan_lines
from tollgate.live.store import Busy, Store, without_thinking


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


# Requests


def test_request_is_the_prompt_and_the_arm_and_nothing_else():
    config = load_config()
    for arm in config.arms.values():
        for family in ("mmlu_pro", "livecodebench"):
            params = request_params(config, arm, family, "The prompt.\n")
            thinking = params.pop("thinking", None)
            assert params == {"model": arm.model, "max_tokens": {"mmlu_pro": 8000, "livecodebench": 20000}[family],
                              "messages": [{"role": "user", "content": "The prompt.\n"}],
                              "output_config": {"effort": arm.effort}}
            assert thinking == ({"type": "disabled"} if arm.id == "haiku-off" else None)


def test_custom_ids_are_valid_unique_and_map_back(bench, tmp_path):
    both = Bench(tmp_path / "2B", gate="2B")
    specs = [s for run in both.config.runs for s in run_specs(both.config, run, both.manifest)]
    ids = [s.custom_id for s in specs]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", i) for i in ids)
    first = run_specs(bench.config, "p1", bench.manifest)[0]
    assert first.custom_id == "p1-haiku-off-000000-s0"


def test_run_sizes(tmp_path):
    bench = Bench(tmp_path, gate="2B")
    sizes = {r.id: len(run_specs(bench.config, r.id, bench.manifest)) for r in bench.config.runs.values()
             if r.split == "cal"}
    assert sizes == {"smoke": 6 * 3, "p1": 5 * 216, "p2": 5 * 128, "p3": 60, "p4": 5 * 30, "bsmoke": 3, "b0": 344,
                     "cprobe": 70, "c0": 5 * 256}


def test_projection_uses_guesses_then_measured_means():
    config = load_config()
    guess = Projector(config).project("sonnet-med", "mmlu_pro", [3000, 3000], batch=True)
    assert guess.basis == "guess"
    assert guess.usd == pytest.approx(2 * (1000 * 2 + 1000 * 10) / 1e6 / 2)
    assert guess.worst_usd == pytest.approx(2 * (1100 * 2 + 8000 * 10) / 1e6 / 2)
    seen = Projector(config, {("sonnet-med", "mmlu_pro"): 0.4}, {("sonnet-med", "mmlu_pro"): [200, 400]})
    measured = seen.project("sonnet-med", "mmlu_pro", [3000], batch=False)
    assert measured.output_tokens == 450 and measured.usd == pytest.approx((1200 * 2 + 450 * 10) / 1e6)


# A whole batch run


def test_batch_run_answers_everything_once_and_the_ledger_matches_the_bill(bench):
    bench.runner().run_batches("p1")
    runner = bench.runner()
    wanted = {s.custom_id for s in run_specs(bench.config, "p1", bench.manifest)}
    assert sorted(bench.server.sent_ids()) == sorted(wanted)
    assert runner.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert not runner.ledger.in_flight and runner.plan("p1") == [] and runner.gave_up("p1") == []
    assert max(len(b["requests"]) for b in bench.server.batches.values()) <= 250
    sizes = len(bench.server.batches)
    bench.runner().run_batches("p1")
    assert len(bench.server.batches) == sizes  # running it again sends nothing


def test_cheapest_arms_go_first_and_the_first_chunk_goes_alone(bench):
    bench.server.polls_needed = 3
    bench.runner().run_batches("p1")
    first = next(iter(bench.server.batches.values()))
    assert {r["params"]["model"] for r in first["requests"]} == {"claude-haiku-5-5"}
    creates = [i for i, c in enumerate(bench.server.calls) if c == ("POST", "/v1/messages/batches")]
    results = [i for i, c in enumerate(bench.server.calls) if c[1].endswith("/results")]
    assert creates[0] < results[0] < creates[1]
    models = [b["requests"][0]["params"]["model"] for b in bench.server.batches.values()]
    assert list(dict.fromkeys(models)) == ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]


def test_raw_results_are_kept_as_returned_but_without_thinking(bench):
    """Whatever a thinking block holds, it never reaches the disk. Everything else does."""
    real = bench.server.message

    def with_reasoning(params, tier):
        message = real(params, tier)
        for block in message["content"]:
            if block["type"] == "thinking":
                block["thinking"] = "first I would"
        message["content"].insert(0, {"type": "redacted_thinking", "data": "sealed"})
        return message

    bench.server.message = with_reasoning
    bench.runner().run_batches("p3")
    bench.runner().run_single("smoke")
    runner, compared = bench.runner(), 0
    for chunk, state in runner.ledger.chunks.items():
        stored = list(runner.store.results(chunk))
        assert not any("thinking" in b["type"] for x in stored for b in x["result"]["message"]["content"])
        assert all(x["result"]["message"]["content"][-1]["text"] for x in stored)
        if state.batch_id:
            sent = [json.loads(x) for x in bench.server.batches[state.batch_id]["results"].splitlines()]
            for message in (x["result"]["message"] for x in sent):
                message["content"] = [b for b in message["content"] if b["type"] == "text"]
            assert stored == sent
            compared += len(stored)
    assert compared == 60
    files = b"".join(gzip.decompress(f.read_bytes()) for f in bench.folder.rglob("*.gz"))
    assert b"first I would" not in files and b"sealed" not in files and b"thinking_tokens" in files


def test_results_are_split_into_lines_wherever_the_download_is_cut():
    lines = [json.dumps({"custom_id": str(i), "result": {"type": "succeeded", "message": {"content": [
        {"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": "é" * i}]}}}).encode()
        for i in range(4)]
    whole = b"\n".join(lines) + b"\n"
    for size in (1, 7, 64, len(whole)):
        found = b"".join(without_thinking(whole[i:i + size] for i in range(0, len(whole), size)))
        rows = [json.loads(x) for x in found.splitlines()]
        assert [r["custom_id"] for r in rows] == ["0", "1", "2", "3"]
        assert [r["result"]["message"]["content"] for r in rows] == [[{"type": "text", "text": "é" * i}]
                                                                     for i in range(4)]


def test_only_failed_requests_are_retried_and_only_so_often(bench):
    tries = {}

    def outcome(custom_id, params):
        tries[custom_id] = tries.get(custom_id, 0) + 1
        number = int(custom_id.split("-")[-2])
        if number == 3:
            return "errored:api_error"
        return ("expired", "canceled")[number % 2] if number in (4, 5) and tries[custom_id] == 1 else "succeeded"

    bench.server.outcome = outcome
    bench.runner().run_batches("p3")
    assert {n for i, n in tries.items() if int(i.split("-")[-2]) not in (3, 4, 5)} == {1}
    assert tries["p3-opus-med-000003-s0"] == 3 and tries["p3-opus-med-000004-s0"] == 2
    runner = bench.runner()
    assert runner.gave_up("p3") == ["p3-opus-med-000003-s0"]
    assert runner.ledger.actual_usd == pytest.approx(bench.server.billed)
    attempts = [r["attempt"] for c in runner.ledger.chunks for r in runner.store.requests(c)
                if r["custom_id"] == "p3-opus-med-000003-s0"]
    assert attempts == [1, 2, 3]


def test_an_invalid_request_stops_the_run_instead_of_being_retried(bench):
    bench.server.outcome = lambda custom_id, params: "errored:invalid_request_error"
    with pytest.raises(NeedsAttention, match="rejected a request"):
        bench.runner().run_batches("p1")
    assert len(bench.server.batches) == 1 and bench.server.billed == 0


# Crashes

STEPS = [("store", "save_requests"), ("ledger", "estimate"), ("api", "create_batch"), ("ledger", "submitted"),
         ("api", "get_batch"), ("store", "save_raw"), ("ledger", "actual")]


class Crash(BaseException):
    """Not an Exception, so nothing in the harness can catch it. Like pulling the plug."""


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("part, method", STEPS)
@pytest.mark.parametrize("nth", [1, 3])
def test_resume_after_a_crash_at_every_step(bench, part, method, when, nth):
    runner = bench.runner()
    target, count = getattr(runner, part), [0]
    real = getattr(target, method)

    def crashing(*args, **kwargs):
        count[0] += 1
        if count[0] == nth and when == "before":
            raise Crash
        value = real(*args, **kwargs)
        if count[0] == nth:
            raise Crash
        return value

    setattr(target, method, crashing)
    with pytest.raises(Crash):
        runner.run_batches("p1")
    bench.runner().run_batches("p1")
    wanted = {s.custom_id for s in run_specs(bench.config, "p1", bench.manifest)}
    assert sorted(bench.server.sent_ids()) == sorted(wanted), "a request was sent twice or not at all"
    after = bench.runner()
    assert after.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12) and not after.ledger.in_flight


def test_crash_window_adopts_the_orphan_batch(bench):
    runner = bench.runner()
    runner.ledger.submitted = lambda *a, **k: (_ for _ in ()).throw(Crash())
    with pytest.raises(Crash):
        runner.run_batches("p3")
    assert len(bench.server.batches) == 1
    again = bench.runner()
    assert [s.batch_id for s in again.ledger.in_flight.values()] == [None]
    again.reconcile()
    assert [s.batch_id for s in again.ledger.in_flight.values()] == ["msgbatch_0000"]
    assert any("not sending it again" in line for line in bench.said)


@pytest.mark.parametrize("lose", ["before", "after"])
def test_a_lost_answer_never_leads_to_a_second_batch(bench, lose):
    bench.server.lose_next_create = lose
    bench.runner().run_batches("p3")
    wanted = {s.custom_id for s in run_specs(bench.config, "p3", bench.manifest)}
    assert sorted(bench.server.sent_ids()) == sorted(wanted)
    kinds = [s.closed.kind for s in bench.runner().ledger.chunks.values()]
    assert kinds.count("void") == (1 if lose == "before" else 0)
    if lose == "before":
        assert sum(bench.slept) >= bench.config.batch["settle_seconds"]  # it looked for a while before giving up


def test_two_candidate_batches_stop_the_run(bench):
    runner = bench.runner()
    runner.ledger.submitted = lambda *a, **k: (_ for _ in ()).throw(Crash())
    with pytest.raises(Crash):
        runner.run_batches("p3")
    only = bench.server.batches["msgbatch_0000"]
    bench.server.batches["msgbatch_9999"] = {**only, "public": {**only["public"], "id": "msgbatch_9999"}}
    with pytest.raises(NeedsAttention, match="2 unclaimed batches"):
        bench.runner().run_batches("p3")


def test_a_batch_with_other_ids_is_never_charged_as_ours(bench):
    runner = bench.runner()
    runner.ledger.submitted = lambda *a, **k: (_ for _ in ()).throw(Crash())
    with pytest.raises(Crash):
        runner.run_batches("p3")
    for r in bench.server.batches["msgbatch_0000"]["requests"]:
        r["custom_id"] = "someone-else-" + r["custom_id"]
    with pytest.raises(NeedsAttention, match="do not match"):
        bench.runner().run_batches("p3")
    assert bench.runner().ledger.actual_usd == 0


@pytest.fixture
def no_sdk_waiting(monkeypatch):
    monkeypatch.setattr("anthropic._base_client.time.sleep", lambda seconds: None)


def test_create_is_sent_once_and_free_calls_are_patient(bench, no_sdk_waiting):
    bench.server.lose_next_create = "after"
    bench.server.offline = 7
    bench.runner().run_batches("p3")
    assert bench.server.calls.count(("POST", "/v1/messages/batches")) == len(bench.server.batches)


def test_an_api_that_never_answers_ends_the_run_with_a_message(bench, no_sdk_waiting):
    bench.server.polls_needed = 10**6
    assert bench.runner().run_batches("p3", max_seconds=600) is False  # out of time, nothing wrong
    bench.server.offline = 10**6
    with pytest.raises(NeedsAttention, match="Nothing is lost"):
        bench.runner().run_batches("p3")
    bench.server.offline, bench.server.polls_needed = 0, 1
    assert bench.runner().run_batches("p3") is True
    assert len(bench.server.sent_ids()) == len(set(bench.server.sent_ids())) == 60


def test_a_refused_batch_is_void_and_stops(bench):
    bench.server.create_status = 400
    with pytest.raises(NeedsAttention, match="was refused. 400"):
        bench.runner().run_batches("p3")
    assert [s.closed.kind for s in bench.runner().ledger.chunks.values()] == ["void"]
    bench.server.create_status = 429
    bench.runner().run_batches("p3")
    assert not bench.runner().plan("p3")


# The cap


@pytest.mark.parametrize("run", ["p2", "p3"])
def test_a_run_that_does_not_fit_is_not_started(tmp_path, run):
    bench = Bench(tmp_path, cap=1.0)
    with pytest.raises(CapExceeded, match="not started"):
        bench.runner().run_batches(run)
    assert not bench.server.batches and not bench.runner().ledger.chunks


def test_the_main_run_goes_as_far_as_the_cap_allows(tmp_path):
    """It does not fit on paper, so it answers the cheap groups whole and stops inside the dearest one."""
    bench = Bench(tmp_path, cap=15.0)
    bench.server.output_tokens = lambda params: params["max_tokens"] * 3 // 10
    first = bench.runner()
    assert "it would stop at the cap" in plan_lines(bench.config, first, "p1")[-1]
    with pytest.raises(CapExceeded, match="run p1 stopped"):
        first.run_batches("p1")
    ledger, answered = bench.runner().ledger, bench.runner()._outcomes()[0]
    assert 12.0 < bench.server.billed <= 15.0 and ledger.actual_usd == pytest.approx(bench.server.billed)
    assert not ledger.in_flight and len(bench.server.sent_ids()) == len(set(bench.server.sent_ids()))
    left = {g.arm: [s.custom_id for s in g.specs] for g in bench.runner().plan("p1") if g.family == "livecodebench"}
    assert set(left) == {"opus-xhigh"} and len(bench.runner().plan("p1")) == 1
    wanted = [s.custom_id for s in run_specs(bench.config, "p1", bench.manifest)
              if s.arm == "opus-xhigh" and s.family == "livecodebench"]
    assert left["opus-xhigh"] == [c for c in wanted if c not in answered] == wanted[-len(left["opus-xhigh"]):]


def test_an_arm_can_be_held_after_its_first_tasks(bench):
    """Its first answers count for the run. Lifting the hold sends the rest and repeats nothing."""
    assert bench.runner().run_batches("p1", hold={"opus-xhigh": 20})
    wanted = [s.custom_id for s in run_specs(bench.config, "p1", bench.manifest)]
    opus = [c for c in wanted if c.startswith("p1-opus-xhigh")]
    first = [c for c in opus if int(c.split("-")[3]) % 128 < 20]  # 128 multiple-choice tasks, then the coding tasks
    assert len(first) == 40
    assert set(bench.server.sent_ids()) == {c for c in wanted if "opus" not in c} | set(first)
    planned = [json.loads(x)["requests"] for x in bench.runner().store.plans_file.read_text().splitlines()]
    assert sum(planned) == 1080  # the projection on record covers the whole run
    assert bench.runner().run_batches("p1")
    assert sorted(bench.server.sent_ids()) == sorted(wanted)


def test_one_long_first_answer_does_not_call_the_main_run_off(tmp_path):
    """After the smoke test the dearest group is priced from one answer. Later answers correct a bad price."""
    bench = Bench(tmp_path, cap=25.0)
    bench.server.output_tokens = lambda params: params["max_tokens"]
    bench.runner().run_single("smoke")
    assert sum(g.projection.usd for g in bench.runner().plan("p1")) > 25.0
    bench.server.output_tokens = lambda params: params["max_tokens"] // 5
    assert bench.runner().run_batches("p1")
    assert not bench.runner().plan("p1") and bench.server.billed <= 25.0


def test_spend_never_crosses_the_cap_even_if_every_answer_is_as_long_as_allowed(tmp_path):
    bench = Bench(tmp_path, cap=25.0)
    bench.server.output_tokens = lambda params: params["max_tokens"]
    with pytest.raises(CapExceeded, match="stopped"):
        bench.runner().run_batches("p1")
    assert 10 < bench.server.billed <= 25.0
    assert bench.runner().ledger.actual_usd == pytest.approx(bench.server.billed)


def test_a_part_of_a_chunk_is_priced_by_its_own_requests(tmp_path):
    """A part of a chunk was sized by the chunk's mean worst case. Where its own first requests are longer than that
    mean, the ledger refused the part, and the run stopped early at every new start. Seen in Gate 2C, block 3."""
    bench = Bench(tmp_path, cap=12.0)
    bench.server.output_tokens = lambda params: params["max_tokens"] // 5
    for wording in bench.prompts.values():  # the prompts get shorter along the fixed order of the tasks
        for i, task in enumerate(wording):
            wording[task] += "x" * (3000 * (len(wording) - i) // len(wording))
    with pytest.raises(CapExceeded, match="run p1 stopped"):  # and not "<chunk> not sent", the ledger's own refusal
        bench.runner().run_batches("p1")
    ledger = bench.runner().ledger
    assert not ledger.in_flight and 10.0 < bench.server.billed <= 12.0
    assert ledger.actual_usd == pytest.approx(bench.server.billed)


def test_two_runs_cannot_spend_at_the_same_time(tmp_path):
    with Store("2A", tmp_path).lock(), pytest.raises(Busy), Store("2A", tmp_path).lock():
        pass


def test_nothing_is_sent_when_the_disk_is_nearly_full(bench, monkeypatch):
    monkeypatch.setattr("tollgate.live.store.MIN_FREE_BYTES", 1e18)
    with pytest.raises(NeedsAttention, match="GB is free"):
        bench.runner().run_batches("p3")
    assert not bench.server.batches


# One request at a time


def test_smoke_run_charges_each_request_to_the_cent(bench):
    bench.runner().run_single("smoke")
    runner = bench.runner()
    assert len(bench.server.bodies) == 18 and runner.ledger.actual_usd == pytest.approx(bench.server.billed, rel=1e-12)
    assert not runner.plan("smoke") and all(s.closed.kind == "actual" for s in runner.ledger.chunks.values())
    assert bench.server.bodies[0]["model"] == "claude-haiku-5-5"


def test_latency_run_streams_and_times_and_alternates_arms(bench):
    bench.runner().run_single("p4")
    assert len(bench.server.bodies) == 150 and all(b["stream"] for b in bench.server.bodies)
    assert len({(b["model"], b["output_config"]["effort"], str(b.get("thinking")))
                for b in bench.server.bodies[:5]}) == 5
    runner = bench.runner()
    chunk = next(iter(runner.ledger.chunks))
    line = next(runner.store.results(chunk))
    assert 0 < line["client"]["first_text_seconds"] <= line["client"]["total_seconds"]
    assert line["result"]["message"]["usage"]["output_tokens"] == 100


def test_an_interrupted_single_request_is_booked_at_its_worst_case_then_redone(bench):
    runner = bench.runner()
    runner.store.save_raw = lambda *a: (_ for _ in ()).throw(Crash())
    with pytest.raises(Crash):
        runner.run_single("smoke")
    bench.runner().run_single("smoke")
    after = bench.runner()
    lost = [s for s in after.ledger.chunks.values() if s.closed.note.startswith("answer lost")]
    assert len(lost) == 1 and lost[0].closed.usd == lost[0].estimate.worst_usd
    assert after.ledger.actual_usd > bench.server.billed and not after.plan("smoke")


# The key and the address


def test_the_key_goes_only_to_anthropic_and_into_no_file(bench, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://example.com")
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "X-Extra: 1")
    bench.runner().run_batches("p3")   # the fake API asserts the host
    assert all(h["authorization"] == f"Bearer {KEY}" and h["anthropic-version"] == "2026-10-21"
               and "x-extra" not in h for h in bench.server.headers)
    files = [f for f in bench.folder.rglob("*") if f.is_file()]
    assert files and not any(KEY.encode() in f.read_bytes() for f in files)
    assert not any(KEY in line for line in bench.said)
    assert "cache_control" not in json.dumps([b["requests"] for b in bench.server.batches.values()])
