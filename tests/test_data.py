"""Shape and null checks. They skip cleanly until `make data` has been run."""

import numpy as np
import pytest

from tollgate.data import response_bank, routerbench
from tollgate.data.download import ChecksumError, git_blob_sha1, sha256_file, verify

needs_rb = pytest.mark.skipif(not routerbench.PARQUET.exists(), reason="run `make data` first")
needs_bank = pytest.mark.skipif(
    not all(response_bank.processed_path(k, s).exists()
            for k in ("scores", "responses", "tasks") for s in response_bank.SPLITS),
    reason="run `make data` first")


def test_hashes_on_a_known_file(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_bytes(b"hello\n")
    assert git_blob_sha1(f) == "ce013625030ba8dba906f756967f9e9ca394464a"
    assert sha256_file(f) == "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03"
    verify(f, size=6)
    with pytest.raises(ChecksumError):
        verify(f, sha256="0" * 64)


def test_reducers_keep_only_small_fields():
    task = {"task_id": "t1", "dataset": "mmlu_pro", "subset": "s", "category": "law",
            "prompt": "x" * 5000, "prompt_sha256": "abc", "reference": "y" * 10_000}
    r = response_bank.reduce_task(task)
    assert len(r["prompt_head"]) == 1500 and r["prompt_chars"] == 5000 and "reference" not in r
    resp = {"task_id": "t1", "dataset": "aime", "model_id": "m", "official_usd": 0.01,
            "usage": {"input": 10, "output": 20, "reasoning_tokens": 5}, "finish_reason": "stop",
            "text": "long answer"}
    r = response_bank.reduce_response(resp)
    assert r["cost_usd"] == 0.01 and r["output_tokens"] == 20 and r["has_text"] and "text" not in r


@pytest.mark.data
@needs_rb
def test_routerbench_shape():
    d = routerbench.load()
    assert d.Q.shape == (36_497, 11) and d.C.shape == (36_497, 11)
    assert len(set(d.eval_name)) == 86
    assert not np.isnan(d.Q).any() and not np.isnan(d.C).any()
    assert (d.Q >= 0).all() and (d.Q <= 1).all() and (d.C > 0).all()
    assert d.models[d.reference] == "gpt-4-1106-preview"


@pytest.mark.data
@needs_bank
def test_response_bank_shape():
    ev, cal = response_bank.load("eval"), response_bank.load("cal")
    assert ev.Q.shape == (13_059, 5) and cal.Q.shape == (256, 5)
    assert ev.models == sorted(ev.models) and ev.models[ev.reference] == "deepseek-v4-pro"
    assert not np.isnan(ev.Q).any() and not np.isnan(ev.C).any() and (ev.C > 0).all()
    assert set(np.unique(ev.Q)) <= {0.0, 1.0}
    assert int(ev.cost_filled.sum()) == 6 and (ev.Q[ev.cost_filled] == 0).all()
    assert int(cal.cost_filled.sum()) == 0
    assert set(ev.family) == {"aime", "gpqa_diamond", "livecodebench", "mmlu_pro"}
