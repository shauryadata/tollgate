"""Prices, costs, the key, and the spend ledger. Nothing here needs a key or the network."""

import json
import pickle
from dataclasses import replace

import pytest

from tollgate.live import config as cfg
from tollgate.live import keys
from tollgate.live.costs import billed_usd, list_usd
from tollgate.live.evaluation import CLAUDE5, RETIRED
from tollgate.live.ledger import CapExceeded, Ledger

CONFIG = cfg.load_config()


# The runs that were open while Gate 2B ran. A finished gate has no open runs, so they are picked by name.
GATE_2B_OPEN = [r for r in CONFIG.runs.values() if r.gate == "2B" and not r.closed]


# Arms and prices


def test_arms_are_the_corrected_table():
    table = {a.id: (a.model, a.thinking, a.effort, a.full_coverage) for a in CONFIG.arms.values()}
    assert table == {
        "haiku-off": ("claude-haiku-5-5", "disabled", "medium", True),
        "haiku-low": ("claude-haiku-5-5", "adaptive", "low", True),
        "haiku-med": ("claude-haiku-5-5", "adaptive", "medium", True),
        "haiku-high": ("claude-haiku-5-5", "adaptive", "high", True),
        "sonnet-low": ("claude-sonnet-5-6", "adaptive", "low", True),
        "sonnet-med": ("claude-sonnet-5-6", "adaptive", "medium", True),
        "opus-xhigh": ("claude-opus-5-6", "adaptive", "xhigh", True),
        "opus-med": ("claude-opus-5-6", "adaptive", "medium", True),
        "opus-low": ("claude-opus-5-6", "adaptive", "low", True),
    }
    assert tuple(a.id for a in CONFIG.arms.values() if a.retired) == RETIRED == ("haiku-off", "haiku-low")


def test_the_config_states_where_prices_come_from_and_the_cap():
    assert CONFIG.price_source["source"].startswith("https://platform.claude.com/docs/")
    assert CONFIG.price_source["checked"].isoformat() == "2026-12-23"
    assert CONFIG.caps == {"gate": "2C", "usd": 50.0, "measured_multiplier": 1.5,
                           "finished": {"2A": 30.0, "2B": 70.0}}
    assert [CONFIG.cap(g) for g in CONFIG.gates] == [30.0, 70.0, 50.0] and CONFIG.gates == ["2A", "2B", "2C"]


def test_full_coverage_runs_use_exactly_the_full_coverage_arms():
    opus = {"opus-low", "opus-med"}  # full arms since Gate 2C. Before it, opus-med had only the 60 tasks of p3
    full = {a.id for a in CONFIG.arms.values() if a.full_coverage} - opus
    new = {"haiku-high", "haiku-low"}  # the first came with Gate 2B, the second with its amendment of Dec 23
    assert all(set(CONFIG.runs[r].arms) == full - new for r in ("p1", "p2", "p4"))
    assert set(CONFIG.runs["p3"].arms) == {"opus-med"} and set(CONFIG.arms) == full | opus
    assert set(CONFIG.runs["smoke"].arms) == set(CONFIG.arms) - new - {"opus-low"}
    assert set(CONFIG.runs["b1"].arms) == full - {"haiku-low"} and set(CONFIG.runs["b0"].arms) == {"haiku-high"}
    assert set(CONFIG.runs["cprobe"].arms) == full - {"haiku-off"}
    assert all(set(r.arms) == full - set(RETIRED) == set(CLAUDE5) for r in GATE_2B_OPEN)
    assert all(set(r.arms) == opus for r in CONFIG.open_runs)


def test_the_runs_of_gate_2b_are_the_table_in_its_resume_prompt():
    """docs/gates/GATE-2B-RESUME-PROMPT.md, steps B, C, and E."""
    assert [r.id for r in CONFIG.runs.values() if r.gate == "2B" and r.closed] == ["bsmoke", "b0", "b1", "cprobe"]
    assert [r.id for r in GATE_2B_OPEN] == ["c0", "c1", "c2", "c4"]
    probe, (c0, c1, c2, c4) = CONFIG.runs["cprobe"], GATE_2B_OPEN
    assert probe.mode == "sync" and set(probe.pick["mmlu_pro"]) == {
        "biology", "economics", "law", "math", "health", "chemistry", "philosophy", "computer science", "psychology",
        "physics"} and set(probe.pick["mmlu_pro"].values()) == {1}
    assert probe.pick["livecodebench"]["hard"] >= 5 and probe.tasks == {"mmlu_pro": 10, "livecodebench": 10}
    assert probe.only == {"livecodebench": ["haiku-low"]} and c0.first_chunks_alone
    # The coding part of c0 went with haiku-low, the only arm that needed it.
    assert [(b.sample_index, b.ranges) for b in CONFIG.blocks("c0")] == [
        (0, {"mmlu_pro": (0, 128)}), (1, {"mmlu_pro": (0, 128)})]
    assert (probe.split, c0.split, c1.split, c2.split) == ("cal", "cal", "eval", "eval")
    assert [(b.sample_index, b.ranges) for b in CONFIG.blocks("c1")] == [
        (0, {"mmlu_pro": (0, 1000), "livecodebench": (0, 242)}),
        (0, {"mmlu_pro": (1000, 2000), "livecodebench": (242, 484)}),
        (0, {"mmlu_pro": (2000, 3000), "livecodebench": (484, 726)}),
        (0, {"mmlu_pro": (3000, 4000), "livecodebench": (726, 967)})]
    # Block 1's coding tasks are the ones that b1 has answered, so none of them is bought twice.
    b1, first = CONFIG.blocks("b1")[0].ranges, CONFIG.blocks("c1")[0].ranges
    assert b1["livecodebench"] == first["livecodebench"] and c1.answered_in == "b1"
    assert [(b.sample_index, b.ranges) for b in CONFIG.blocks("c2")] == [
        (1, {"mmlu_pro": (0, 500), "livecodebench": (0, 200)})]
    assert c4.cut_off_in == ("b1", "c1") and set(CONFIG.for_run("c4").max_tokens.values()) == {64_000}
    assert CONFIG.for_run("c1") is CONFIG and CONFIG.max_tokens == {"mmlu_pro": 8000, "livecodebench": 20_000}
    assert (CONFIG.batch["first_chunk"], CONFIG.batch["max_refused_share"]) == (50, 0.02)


def test_no_open_run_sends_the_banks_mmlu_pro_prompt():
    for run in [*GATE_2B_OPEN, *CONFIG.open_runs]:
        assert CONFIG.prompt_of(run.id, "mmlu_pro") == "answer_only"
        assert CONFIG.prompt_of(run.id, "livecodebench") == "bank"
    assert {CONFIG.prompt_of(r, "mmlu_pro") for r in ("p1", "p2", "b0", "b1")} == {"bank"}
    assert "never sent again" in CONFIG.forbidden("sonnet-low", "mmlu_pro", "bank")
    assert CONFIG.forbidden("sonnet-low", "livecodebench", "bank") is None
    assert "retired" in CONFIG.forbidden("haiku-off", "livecodebench", "bank")


def test_a_smaller_target_keeps_the_blocks_and_shortens_the_last():
    """What the stop rule does: only the number of MMLU-Pro tasks changes."""
    runs = {"c1": replace(CONFIG.runs["c1"], tasks={"mmlu_pro": 3250, "livecodebench": 967})}
    ranges = [b.ranges for b in replace(CONFIG, runs=runs).blocks("c1")]
    assert [r["mmlu_pro"] for r in ranges] == [(0, 1000), (1000, 2000), (2000, 3000), (3000, 3250)]
    assert ranges[3]["livecodebench"] == (726, 967)


@pytest.mark.parametrize("model, tokens_in, tokens_out, listed", [
    ("claude-haiku-5-5", 1_000_000 // 10, 0, 0.01),       # 100k in at $0.10 per million
    ("claude-haiku-5-5", 1500, 400, 0.00035),             # 1500*0.10 + 400*0.50 = 350 per million
    ("claude-sonnet-5-6", 1500, 1000, 0.013),             # 1500*2 + 1000*10 = 13,000 per million
    ("claude-opus-5-6", 2000, 3500, 0.078),               # 2000*4 + 3500*20 = 78,000 per million
])
def test_costs_match_hand_arithmetic(model, tokens_in, tokens_out, listed):
    assert list_usd(CONFIG, model, tokens_in, tokens_out) == pytest.approx(listed, rel=1e-12)
    assert billed_usd(CONFIG, model, tokens_in, tokens_out, batch=False) == pytest.approx(listed, rel=1e-12)
    assert billed_usd(CONFIG, model, tokens_in, tokens_out, batch=True) == pytest.approx(listed / 2, rel=1e-12)


def test_a_prompt_in_the_dearer_haiku_tier_is_refused():
    with pytest.raises(ValueError, match="priced differently"):
        list_usd(CONFIG, "claude-haiku-5-5", 100_001, 10)


def test_config_rejects_settings_the_api_would_reject(tmp_path):
    text = cfg.CONFIG_FILE.read_text()
    bad = tmp_path / "live.toml"
    bad.write_text(text.replace('thinking = "disabled"\neffort = "medium"', 'thinking = "disabled"\neffort = "xhigh"'))
    with pytest.raises(cfg.ConfigError, match="disabled thinking"):
        cfg.load_config(bad)
    bad.write_text(text.replace("livecodebench = 20000", "livecodebench = 30000"))
    with pytest.raises(cfg.ConfigError, match="not streamed"):
        cfg.load_config(bad)
    main = text.index("[runs.d1]")  # the main run of the active gate. A finished gate sends nothing anyway
    for old, new, why in (('gate = "2B"\npurpose = "The main run: ', 'gate = "2D"\npurpose = "The main run: ',
                           "unknown gate"),
                          ("block = { mmlu_pro = 1000, livecodebench = 242 }\n", "block = { livecodebench = 242 }\n",
                           "a size for each family"),
                          ("max_tokens = 64000\n", "", "known runs, a limit"),
                          ('cut_off_in = ["b1", "c1"]', 'cut_off_in = ["b1", "b9"]', "known runs, a limit"),
                          ("2A = 30.00", "2C = 30.00", "cannot be a finished one|unknown gate"),
                          ("hard = 5\n", "hard = 4\n", "do not add up"),
                          ('answered_in = "b1"', 'answered_in = "b9"', "unknown run"),
                          ("first_chunk = 50", "first_chunk = 251", "the first one is not the largest")):
        assert text.count(old) == 1, old
        bad.write_text(text.replace(old, new))
        with pytest.raises(cfg.ConfigError, match=why):
            cfg.load_config(bad)
    # An open run can neither send the bank's MMLU-Pro prompt nor ask the retired arm.
    for old, new, why in (('prompt = { mmlu_pro = "answer_only" }\n', "", "run d1: the bank prompt of mmlu_pro is"),
                          ('arms = [', 'arms = ["haiku-low", ', "run d1: haiku-low is retired"),
                          ('"answer_only"', '"other"', "no wording other for mmlu_pro")):
        bad.write_text(text[:main] + text[main:].replace(old, new, 1))
        with pytest.raises(cfg.ConfigError, match=why):
            cfg.load_config(bad)
    # Gate 2B is finished, so its runs are open to nothing, with or without the date that closed them.
    bad.write_text(text.replace("closed = 2026-12-23\n", ""))
    assert {r.gate for r in cfg.load_config(bad).open_runs} == {"2C"}


# The key


def write_env(tmp_path, text):
    file = tmp_path / ".env"
    file.write_text(text)
    return file


def test_key_is_read_from_env_file_and_never_shown(tmp_path):
    file = write_env(tmp_path, "# comment\nOTHER=1\nTOLLGATE_ANTHROPIC_API_KEY='value-under-test'\n")
    secret = keys.load_key(file, environ={})
    assert secret.reveal() == "value-under-test"
    for shown in (repr(secret), str(secret), f"{secret}", f"{secret!r}", repr({"key": secret})):
        assert "value-under-test" not in shown
    with pytest.raises(TypeError):
        pickle.dumps(secret)


def test_missing_or_empty_key(tmp_path):
    assert not keys.key_present(tmp_path / ".env")
    empty = write_env(tmp_path, "TOLLGATE_ANTHROPIC_API_KEY=\n")
    assert not keys.key_present(empty)
    with pytest.raises(keys.KeyProblem, match="missing"):
        keys.load_key(empty, environ={})


def test_refuses_when_the_shared_key_name_is_set(tmp_path):
    good = "TOLLGATE_ANTHROPIC_API_KEY=value-under-test\n"
    with pytest.raises(keys.KeyProblem, match="ANTHROPIC_API_KEY is set in the environment") as err:
        keys.load_key(write_env(tmp_path, good), environ={"ANTHROPIC_API_KEY": "someone-elses"})
    assert "someone-elses" not in str(err.value) and "value-under-test" not in str(err.value)
    with pytest.raises(keys.KeyProblem, match="set in .env"):
        keys.load_key(write_env(tmp_path, good + "ANTHROPIC_API_KEY=x\n"), environ={})


# The ledger


def ledger(tmp_path, cap=25.0):
    return Ledger(tmp_path / "ledger.jsonl", "2A", cap)


def estimate(book, chunk, usd, worst=None, requests=10):
    book.estimate(chunk, run="p1", arm="haiku-off", family="mmlu_pro", mode="batch", requests=requests, usd=usd,
                  worst_usd=usd if worst is None else worst)


def test_cap_counts_spent_in_flight_and_next(tmp_path):
    book = ledger(tmp_path, cap=10.0)
    estimate(book, "a", 4.0)
    book.submitted("a", "msgbatch_a")
    book.actual("a", 3.0, 10)
    estimate(book, "b", 5.0)
    assert (book.actual_usd, book.in_flight_usd) == (3.0, 5.0)
    assert book.refusal(2.0, 2.0) is None                      # 3 + 5 + 2 = 10, exactly the cap
    assert "over the $10.00 cap" in book.refusal(2.01, 2.01)
    size = book.file.stat().st_size
    with pytest.raises(CapExceeded):
        estimate(book, "c", 2.01)
    assert book.file.stat().st_size == size and "c" not in book.chunks  # a refused chunk leaves no trace


def test_cap_also_holds_in_the_worst_case(tmp_path):
    book = ledger(tmp_path, cap=10.0)
    estimate(book, "a", 1.0, worst=6.0)
    assert "worst-case" in book.refusal(1.0, 4.5)
    assert book.refusal(1.0, 4.0) is None


def test_ledger_survives_a_restart(tmp_path):
    book = ledger(tmp_path)
    estimate(book, "a", 1.0)
    book.submitted("a", "msgbatch_a")
    estimate(book, "b", 2.0)
    book.void("b", "never created")
    estimate(book, "c", 3.0)
    book.actual("a", 0.75, 9)
    again = ledger(tmp_path)
    assert again.actual_usd == 0.75 and list(again.in_flight) == ["c"] and again.in_flight_usd == 3.0
    assert again.chunks["a"].batch_id == "msgbatch_a" and again.chunks["a"].closed.requests == 9


def test_a_chunk_is_charged_once_and_submitted_once(tmp_path):
    book = ledger(tmp_path)
    estimate(book, "a", 1.0)
    book.submitted("a", "msgbatch_a")
    for again in (lambda: book.submitted("a", "msgbatch_b"), lambda: estimate(book, "a", 1.0)):
        with pytest.raises(ValueError):
            again()
    book.actual("a", 0.5, 10)
    for again in (lambda: book.actual("a", 0.5, 10), lambda: book.void("a", "x"), lambda: book.actual("zz", 1, 1)):
        with pytest.raises(ValueError):
            again()
    assert ledger(tmp_path).actual_usd == 0.5


def test_a_line_cut_short_by_a_crash_is_skipped_and_closed_off(tmp_path):
    book = ledger(tmp_path)
    estimate(book, "a", 1.0)
    with open(book.file, "a") as f:
        f.write('{"time": "2026-12-22T15:0')
    again = ledger(tmp_path)
    assert again.torn_lines == 1 and list(again.in_flight) == ["a"]
    again.void("a", "never created")
    final = ledger(tmp_path)
    assert final.torn_lines == 1 and not final.in_flight


def test_failed_write_changes_nothing(tmp_path, monkeypatch):
    book = ledger(tmp_path)
    estimate(book, "a", 1.0)

    def full_disk(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("tollgate.live.ledger.append_line", full_disk)
    with pytest.raises(OSError):
        estimate(book, "b", 1.0)
    with pytest.raises(OSError):
        book.submitted("a", "msgbatch_a")
    assert "b" not in book.chunks and book.chunks["a"].batch_id is None


def test_another_gates_lines_do_not_count(tmp_path):
    book = ledger(tmp_path)
    estimate(book, "a", 1.0)
    book.actual("a", 1.0, 10)
    assert Ledger(book.file, "2B", 60.0).actual_usd == 0.0


def test_ledger_lines_have_every_field(tmp_path):
    book = ledger(tmp_path)
    estimate(book, "a", 1.0)
    book.submitted("a", "msgbatch_a")
    book.actual("a", 1.0, 10)
    lines = [json.loads(x) for x in book.file.read_text().splitlines()]
    assert [x["kind"] for x in lines] == ["estimate", "submitted", "actual"]
    assert all(list(x) == list(lines[0]) for x in lines)
