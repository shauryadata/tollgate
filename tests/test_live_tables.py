"""The Parquet tables, their schema page, the status screen, and the command line."""

import subprocess
from collections import Counter
from dataclasses import replace

import pandas as pd
import pyarrow.parquet as pq
import pytest
from live_fakes import Bench

from tollgate.live import __main__ as cli
from tollgate.live import tables
from tollgate.live.preflight import preflight, tokens_per_char, why_not_ready
from tollgate.live.status import plan_lines, status_lines
from tollgate.live.store import Store
from tollgate.paths import ROOT


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


def build(bench):
    return tables.build(bench.config, Store("2A", bench.folder))


def test_tables_follow_the_schema_and_add_up_to_the_ledger(bench):
    bench.runner().run_batches("p3")
    bench.runner().run_single("smoke")
    built = build(bench)
    for name, table in built.items():
        file = tables.table_file(Store("2A", bench.folder), name)
        assert pq.read_schema(file).equals(tables.SCHEMAS[name]) and len(table) == 78
    joined = built["requests"].merge(built["responses"], on="request_id", validate="one_to_one")
    assert len(joined) == 78 and set(joined["status"]) == {"succeeded"}
    assert joined["billed_cost_usd"].sum() == pytest.approx(bench.server.billed, rel=1e-12)
    batch = joined[joined["mode"] == "batch"]
    assert batch["billed_cost_usd"].to_numpy() == pytest.approx(batch["list_cost_usd"].to_numpy() / 2)
    assert batch["batch_id"].notna().all() and batch["total_seconds"].isna().all()
    single = joined[joined["mode"] == "sync"]
    assert single["billed_cost_usd"].equals(single["list_cost_usd"]) and single["total_seconds"].notna().all()
    assert set(joined.loc[joined["arm"] == "haiku-off", "thinking_tokens"]) == {0}


def test_failed_and_lost_requests_have_rows_without_tokens(bench):
    bench.server.outcome = lambda custom_id, params: "errored:api_error" if "-000003-" in custom_id else "succeeded"
    bench.runner().run_batches("p3")
    runner = bench.runner()
    runner.store.save_raw = lambda *a: (_ for _ in ()).throw(KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        runner.run_single("smoke")
    bench.runner().run_single("smoke")
    built = build(bench)
    failed = built["responses"][built["responses"]["status"] == "errored"]
    assert list(failed["request_id"]) == [f"p3-opus-med-000003-s0-a{i}" for i in (1, 2, 3)]
    assert set(failed["error_type"]) == {"api_error"} and failed["billed_cost_usd"].sum() == 0
    lost = built["responses"][built["responses"]["status"] == "lost"].iloc[0]
    assert lost["request_id"].endswith("-a1") and lost["billed_cost_usd"] > 0 and pd.isna(lost["list_cost_usd"])
    assert built["responses"]["billed_cost_usd"].sum() == pytest.approx(bench.runner().ledger.actual_usd)


def test_no_table_holds_a_prompt_or_an_answer(bench):
    bench.runner().run_batches("p3")
    text = "".join(t.to_csv() for t in build(bench).values())
    assert "Question about" not in text and "the answer is" not in text


def test_a_missing_required_value_or_a_repeated_key_is_an_error(tmp_path):
    row = {"request_id": "a", "grader": "mcq", "grader_version": "1", "quality": 1, "parse_ok": True,
           "parsed_answer": None, "outcome": "correct", "graded_at": pd.Timestamp("2026-12-22", tz="UTC")}
    store = Store("2A", tmp_path)
    assert len(tables.write(store, "grades", [row])) == 1
    with pytest.raises(ValueError, match="missing values"):
        tables.write(store, "grades", [{**row, "quality": None}])
    with pytest.raises(ValueError, match="twice"):
        tables.write(store, "grades", [row, row])


def test_schema_page_is_current():
    assert (ROOT / "docs/live/SCHEMA.md").read_text() == tables.schema_markdown()


def test_the_schema_page_explains_every_column_of_the_tables_in_git():
    above = {f.name for schema in tables.SCHEMAS.values() for f in schema}
    for files, _, columns in tables.IN_GIT:
        for file in (ROOT / f for f in files):
            if file.exists():
                header = file.read_text().split("\n", 1)[0].split(",")
                assert set(columns) <= set(header) <= above | set(columns), file.name


def test_answers_are_read_from_text_blocks_only():
    content = [{"type": "thinking", "thinking": "the answer is (A)", "signature": "x"},
               {"type": "text", "text": "The answer "}, {"type": "text", "text": "is (B)."}]
    assert tables.answer_text({"content": content}) == "The answer is (B)."


def test_status_shows_what_the_gate_asks_for(bench):
    runner = bench.runner()
    runner.ledger.submitted = lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        runner.run_batches("p3")
    text = "\n".join(status_lines(bench.config, [bench.runner()], key=False, docker=None, free_gb=12.34))
    for part in ("key present      no", "docker           not available", "free disk        12.3 GB",
                 "$0.0000 of the $25.00 cap", "1 chunks", "no batch id yet"):
        assert part in text
    assert "yes" in status_lines(bench.config, [bench.runner()], key=True, docker="29", free_gb=1)[0]


def test_dry_run_prints_count_and_cost_and_sends_nothing(bench, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_runner", lambda config, api=None, gate=None: bench.runner())
    monkeypatch.setattr(cli, "refuse_shared_key", lambda: None)
    assert cli.main(["run", "p1"]) == 0
    printed = capsys.readouterr().out
    assert "requests         1080" in printed and "projected bill   $" in printed and "dry run" in printed
    assert not bench.server.calls and not bench.runner().ledger.chunks
    assert "DOES NOT FIT" in "\n".join(plan_lines(bench.config, Bench(bench.folder, cap=1.0).runner(), "p2"))


def test_execute_needs_a_clean_preflight_and_the_active_gate(tmp_path, monkeypatch, capsys):
    benches = {gate: Bench(tmp_path, gate=gate) for gate in ("2A", "2B")}
    monkeypatch.setattr(cli, "_runner", lambda config, api=None, gate=None: benches[gate].runner())
    monkeypatch.setattr(cli, "load_config", lambda: benches["2B"].config)
    monkeypatch.setattr(cli, "refuse_shared_key", lambda: None)
    monkeypatch.setattr("tollgate.live.preflight.load_report", lambda: None)
    assert cli.main(["run", "c1", "--execute"]) == 1 and "preflight` first" in capsys.readouterr().out
    assert cli.main(["run", "p1", "--execute"]) == 1 and "gate 2A is finished" in capsys.readouterr().out
    assert cli.main(["run", "c1", "--blocks", "5"]) == 2 and "has 4" in capsys.readouterr().out
    assert not any(b.server.calls for b in benches.values())


def test_every_command_refuses_when_the_shared_key_is_set(monkeypatch, capsys):
    shared = {"ANTHROPIC_API_KEY": "x"}
    monkeypatch.setattr(cli, "refuse_shared_key", lambda: cli.load_key(ROOT / "no-such-file", shared))
    for command in (["status"], ["run", "p1"], ["run", "p1", "--execute"], ["preflight"]):
        assert cli.main(command) == 1
        assert "refused: ANTHROPIC_API_KEY is set in the environment" in capsys.readouterr().out


def test_preflight_reads_capabilities_and_measures_prompts(tmp_path):
    bench = Bench(tmp_path, gate="2B")
    report = preflight(bench.config, bench.api(), bench.manifest, bench.prompts, tmp_path / "preflight.json")
    assert report["problems"] == [] and why_not_ready(bench.config, report) is None
    arms, wording = bench.config.runs["c1"].arms, {"mmlu_pro": "answer_only", "livecodebench": "bank"}
    assert set(tokens_per_char(report)) == {(a, f) for a in arms for f in bench.config.families}
    measured = Counter((c["arm"], c["family"], c["split"]) for c in report["token_counts"])
    assert set(measured) == {*((a, f, "eval") for a in arms for f in bench.config.families),
                             *((a, "mmlu_pro", "cal") for a in arms)}
    # The first 8 of each batch run. The repeat run starts at the first coding task, the main run after b1's.
    assert set(measured.values()) == {8, 8 + 3}
    opened = replace(bench.config, runs={**bench.config.runs, "cprobe": replace(
        bench.config.runs["cprobe"], closed=None)})
    more = preflight(opened, bench.api(), bench.manifest, bench.prompts, tmp_path / "p.json")["token_counts"]
    assert Counter(c["arm"] for c in more)["haiku-low"] == 20  # of single requests every prompt is counted
    assert {(c["family"], c["prompt"]) for c in report["token_counts"]} == set(wording.items())
    counted = [b["messages"][0]["content"] for b in bench.server.counted]
    assert not any(t.startswith("Question about mmlu") for t in counted)  # not even the free counter gets the old one
    for part in ({"split": "eval"}, {"prompt": "bank"}):
        (key, value), = part.items()
        less = {**report, "token_counts": [c for c in report["token_counts"] if c[key] != value]}
        assert "does not cover" in why_not_ready(bench.config, less)
    other = {**report, "token_counts": [{**c, "prompt": "bank"} for c in report["token_counts"]]}
    assert "does not cover" in why_not_ready(bench.config, other)  # the old prompt says nothing about the new one
    bench.server.unsupported = {("claude-opus-5-6", "xhigh"), ("claude-haiku-5-5", "disabled")}
    problems = preflight(bench.config, bench.api(), bench.manifest, bench.prompts, tmp_path / "p.json")["problems"]
    assert problems == ["haiku-off: claude-haiku-5-5 does not support disabled thinking",
                        "opus-xhigh: claude-opus-5-6 does not support effort xhigh"]
    bench.config = replace(bench.config, runs={**bench.config.runs, "c4": replace(
        bench.config.runs["c4"], max_tokens=128_001)})
    problems = preflight(bench.config, bench.api(), bench.manifest, bench.prompts, tmp_path / "p.json")["problems"]
    assert "opus-xhigh: claude-opus-5-6 does not support this output limit" in problems
    assert "does not support" in why_not_ready(bench.config, {"problems": problems})


# Repo-wide rules


def test_no_tracked_file_holds_an_anthropic_key():
    marker = "sk-" + "ant-"  # split, so that this file passes its own scan

    def files_with(pattern):
        found = subprocess.run(["git", "grep", "-la", "--cached", "-E", "-e", pattern], cwd=ROOT, capture_output=True,
                               text=True)
        assert found.returncode in (0, 1), found.stderr
        return set(found.stdout.splitlines())

    # The gate prompt names the bare marker when it asks for this test. Nothing may follow the marker anywhere.
    assert files_with(marker) <= {"docs/gates/GATE-2A-PROMPT.md"} and not files_with(marker + "[A-Za-z0-9]")


def test_env_file_is_ignored():
    assert subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT).returncode == 0
    assert subprocess.run(["git", "ls-files", "--error-unmatch", ".env"], cwd=ROOT, capture_output=True).returncode


def test_the_submission_still_runs_exactly_its_21_scripts():
    source = (ROOT / "experiments/run_all.py").read_text()
    assert 'glob("[0-9][0-9]_*.py")' in source
    scripts = sorted(p.name[:2] for p in (ROOT / "experiments").glob("[0-9][0-9]_*.py"))
    assert scripts == [f"{i:02d}" for i in range(1, 22)]
