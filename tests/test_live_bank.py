"""The task manifest and the extraction of manifest tasks from the bank's source files."""

import gzip
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from tollgate.data.response_bank import processed_path
from tollgate.live import bank
from tollgate.live.config import MANIFEST_FILE, load_config

# SHA-256 of the whole manifest file as Gate 2A committed it: the header and 4,516 tasks.
GATE_2A_MANIFEST = "b1ec10df9b87028e9cd1b2983781972ab9d6548e3a6c7d08d5797fe61472c626"


def tasks_table(sizes):
    rows = [{"task_id": f"t:{s}{i}", "subset": s, "family": "mmlu_pro"} for s, n in sizes.items() for i in range(n)]
    return pd.DataFrame(rows)


def test_every_prefix_is_a_near_proportional_sample():
    sizes = {"a": 400, "b": 90, "c": 10}
    ordered = bank.stratified_order(tasks_table(sizes))
    assert sorted(ordered["task_id"]) == sorted(tasks_table(sizes)["task_id"])
    for cut in (10, 25, 50, 137, 250, 499):
        counts = ordered.head(cut)["subset"].value_counts()
        assert all(abs(counts.get(s, 0) - cut * n / 500) <= 2 for s, n in sizes.items())


def test_order_follows_the_rule_and_ignores_the_input_order():
    table = tasks_table({"a": 3, "b": 2})
    ordered = bank.stratified_order(table)
    assert ordered.equals(bank.stratified_order(table.sample(frac=1, random_state=1)).reindex(columns=ordered.columns))
    rng = np.random.default_rng(608)
    a, b = rng.permutation(["t:a0", "t:a1", "t:a2"]), rng.permutation(["t:b0", "t:b1"])
    keys = {**dict(zip(a, [1 / 6, 3 / 6, 5 / 6], strict=True)), **dict(zip(b, [1 / 4, 3 / 4], strict=True))}
    assert list(ordered["task_id"]) == sorted(keys, key=lambda t: (keys[t], t))


def test_committed_manifest_holds_ids_and_hashes_only():
    m = pd.read_csv(MANIFEST_FILE)
    assert list(m.columns) == bank.MANIFEST_COLUMNS and not m["task_id"].duplicated().any()
    assert m["prompt_sha256"].str.fullmatch(r"[0-9a-f]{64}").all() and m["task_id"].str.len().max() < 40
    counts = m.groupby(["split", "family"]).size().to_dict()
    assert counts[("cal", "mmlu_pro")] == 128 and counts[("eval", "mmlu_pro")] == 4000
    if load_config().code_family["enabled"]:
        assert counts[("cal", "livecodebench")] == 88 and counts[("eval", "livecodebench")] == 967
    for _, g in m.groupby(["split", "family"]):
        assert list(g["order"]) == list(range(len(g)))


def test_the_tasks_of_gate_2a_kept_their_rows():
    """Gate 2B added coding tasks at the end. A row's number goes into the ids of paid answers, so none may move."""
    first = b"".join(MANIFEST_FILE.read_bytes().splitlines(keepends=True)[:4517])
    assert hashlib.sha256(first).hexdigest() == GATE_2A_MANIFEST


@pytest.mark.data
@pytest.mark.skipif(not processed_path("tasks", "eval").exists(), reason="run `make data` first")
def test_committed_manifest_is_what_the_rule_gives():
    pd.testing.assert_frame_equal(pd.read_csv(MANIFEST_FILE), bank.build_manifest(load_config()), check_dtype=False)


def fake_source(prompt="Question?"):
    digest = hashlib.sha256(b"Question?").hexdigest()
    manifest = pd.DataFrame([{"task_id": t, "family": f, "subset": "s", "split": "cal", "order": 0,
                              "prompt_sha256": digest}
                             for t, f in (("mmlu_pro:1", "mmlu_pro"), ("livecodebench:9_A", "livecodebench"))])
    records = [
        {"task_id": "aime:1", "dataset": "aime", "prompt": "unused", "evaluation": {}, "prompt_sha256": "0"},
        {"task_id": "mmlu_pro:1", "dataset": "mmlu_pro", "prompt": prompt, "prompt_sha256": digest,
         "evaluation": {"answer": "B", "kind": "multiple_choice", "labels": "ABCD"}},
        {"task_id": "livecodebench:9_A", "dataset": "livecodebench", "prompt": prompt, "prompt_sha256": digest,
         "evaluation": {"kind": "livecodebench_official", "metadata": "{}", "private_test_cases": "opaque=="}},
    ]
    return manifest, lambda *_: iter(records)


def test_extract_keeps_manifest_tasks_and_leaves_test_cases_encoded(tmp_path):
    manifest, stream = fake_source()
    bank.extract_tasks("cal", manifest, tmp_path, stream)
    table = pd.read_parquet(tmp_path / "tasks_cal.parquet").set_index("task_id")
    assert list(table.index) == ["mmlu_pro:1", "livecodebench:9_A"]
    assert json.loads(table.at["mmlu_pro:1", "evaluation"])["answer"] == "B"
    assert "opaque" not in table.at["livecodebench:9_A", "evaluation"]
    stored = json.loads(gzip.decompress(bank.tests_file("livecodebench:9_A", tmp_path).read_bytes()))
    assert stored["private_test_cases"] == "opaque=="


def test_the_disk_check_asks_about_the_folder_it_fills(tmp_path, monkeypatch):
    """A fresh clone has no data folder at all, and the tests may be on another disk behind a link."""
    asked = []
    monkeypatch.setattr(bank.shutil, "disk_usage", lambda folder: asked.append(folder) or type("U", (), {"free": 1e9}))
    manifest, stream = fake_source()
    with pytest.raises(bank.BankError, match="less than 3 GB is free"):
        bank.extract_tasks("cal", manifest, tmp_path, stream)
    assert asked == [tmp_path / "code_tests"] and not (tmp_path / "tasks_cal.parquet").exists()


def test_a_changed_prompt_stops_the_extraction(tmp_path):
    manifest, stream = fake_source(prompt="Question? Edited.")
    with pytest.raises(bank.BankError, match="published hash"):
        bank.extract_tasks("cal", manifest, tmp_path, stream)
    assert not (tmp_path / "tasks_cal.parquet").exists()


def test_a_bad_source_hash_leaves_nothing_final(tmp_path):
    manifest, stream = fake_source()

    def broken(*args):
        yield from stream(*args)
        raise RuntimeError("sha256 does not match")

    with pytest.raises(RuntimeError):
        bank.extract_tasks("cal", manifest, tmp_path, broken)
    assert not (tmp_path / "tasks_cal.parquet").exists()
    assert not bank.tests_file("livecodebench:9_A", tmp_path).exists()


def test_responses_cover_all_five_models(tmp_path):
    manifest, _ = fake_source()
    rows = [{"task_id": t, "dataset": "x", "model_id": f"m{i}", "text": None if i == 0 else "The answer is (B).",
             "finish_reason": "stop"} for t in [*manifest["task_id"], "aime:1"] for i in range(5)]
    out = pd.read_parquet(bank.extract_responses("cal", manifest, tmp_path, lambda *_: iter(rows)))
    assert len(out) == 10 and out["text"].isna().sum() == 2 and "aime:1" not in set(out["task_id"])
    with pytest.raises(bank.BankError):
        bank.extract_responses("cal", manifest, tmp_path, lambda *_: iter([r for r in rows if r["model_id"] != "m1"]))
    with pytest.raises(bank.BankError):
        bank.extract_responses("cal", manifest, tmp_path, lambda *_: iter([*rows, rows[1]]))


def test_a_cell_the_bank_scored_without_a_response_becomes_a_row_without_text(tmp_path):
    manifest, _ = fake_source()
    rows = [{"task_id": t, "dataset": "x", "model_id": f"m{i}", "text": "The answer is (B).", "finish_reason": "stop"}
            for t in manifest["task_id"] for i in range(5)]
    out = pd.read_parquet(bank.extract_responses("cal", manifest, tmp_path, lambda *_: iter(rows[1:])))
    empty = out[out["text"].isna()]
    assert None in list(bank.load_bank("responses", "cal", tmp_path)["text"])  # not NaN, which is a float
    assert len(out) == 10 and list(empty["task_id"]) == ["mmlu_pro:1"] and list(empty["model_id"]) == ["m0"]
