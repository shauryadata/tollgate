"""Remove the thinking blocks from the raw results that were saved before the harness left them out.

Since Dec 23, 18:00 UTC the harness drops these blocks as it saves a result (tollgate.live.store). The files from
before still held them, most of them empty. This project never stores a model's reasoning, so they are removed here:
the cleaned file is written beside the original, every other field of every record is compared, and only then is the
original replaced. Nothing that a block holds is printed or copied. Only its type is read.

Writes results/live/thinking_removed.json, the files and the counts. A second run finds nothing left to remove and
keeps the record of the first.
"""

import gzip
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from tollgate.live import tables
from tollgate.live.config import LIVE_DATA, LIVE_RESULTS, load_config
from tollgate.live.ledger import Ledger, gates_in
from tollgate.live.store import THINKING, Store, without_thinking
from tollgate.results import Run

STRIPPED_SINCE = datetime(2026, 12, 23, 18, 0, tzinfo=UTC)
OUT = LIVE_RESULTS / "thinking_removed.json"


def records(file: Path) -> list[dict]:
    with gzip.open(file) as f:
        return [json.loads(line) for line in f if line.strip()]


def blocks_in(rows: list[dict]) -> Counter:
    """How many blocks of each thinking type the records hold. Only the type of a block is looked at."""
    found = Counter()
    for row in rows:
        for block in (row["result"].get("message") or {}).get("content", ()):
            if block["type"] in THINKING:
                found[block["type"]] += 1
    return found


def all_else_equal(old: dict, new: dict) -> bool:
    """True if the new record is the old one without its thinking blocks, and nothing else differs."""
    a, b = json.loads(json.dumps(old)), json.loads(json.dumps(new))
    before, after = a["result"].get("message"), b["result"].get("message")
    if (before is None) != (after is None):
        return False
    if before is not None:
        kept = [block for block in before.pop("content") if block["type"] not in THINKING]
        if kept != after.pop("content"):
            return False
    return a == b


def clean(store: Store, chunk: str) -> dict | None:
    """Clean one file. None if it holds no thinking block."""
    file = store.raw_file(chunk)
    old = records(file)
    found = blocks_in(old)
    if not found:
        return None
    beside = file.with_name(file.name + ".clean")
    with gzip.open(file) as f, open(beside, "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as out:
            for line in without_thinking(iter(lambda: f.read(1 << 20), b"")):
                out.write(line)
        raw.flush()
        os.fsync(raw.fileno())
    new = records(beside)
    if len(new) != len(old) or blocks_in(new) or not all(all_else_equal(a, b) for a, b in zip(old, new, strict=True)):
        beside.unlink()
        raise SystemExit(f"{file.name}: the cleaned file differs in more than its thinking blocks. Nothing replaced")
    with_any = sum(bool(blocks_in([row])) for row in old)
    os.replace(beside, file)
    return {"records": len(old), "records_with_a_block": with_any, "blocks_removed": dict(found)}


def main() -> None:
    run, config = Run(__file__), load_config()
    before = tables.build(config, Store("2A"))
    rows, checked = [], Counter()
    for gate in gates_in(Store("2A").ledger_file):
        store = Store(gate)
        for chunk, state in Ledger(store.ledger_file, gate, float("inf")).chunks.items():
            if not store.has_raw(chunk):
                continue
            checked[gate] += 1
            found = clean(store, chunk)
            if found:
                saved = datetime.fromisoformat(state.closed.time)
                rows.append({"gate": gate, "run": state.estimate.run, "file": f"raw/{gate}/{chunk}.jsonl.gz",
                             "saved_utc": saved.isoformat(timespec="seconds"),
                             "saved_before_the_harness_left_them_out": saved < STRIPPED_SINCE, **found})
    after = tables.build(config, Store("2A"))
    for name in before:
        pd.testing.assert_frame_equal(before[name], after[name])
    left = sum(sum(blocks_in(records(f)).values()) for f in sorted((LIVE_DATA / "raw").glob("*/*.jsonl.gz")))
    if left:
        raise SystemExit(f"{left} thinking blocks are still there")
    if not rows and OUT.exists():
        print("nothing left to remove. The record of the first run is kept")
        return
    kinds = Counter()
    for r in rows:
        kinds.update(r["blocks_removed"])
    run.write("live/thinking_removed", {
        "stripped_on_saving_since_utc": STRIPPED_SINCE.isoformat(timespec="seconds"),
        "files_checked": dict(checked), "files_cleaned": len(rows),
        "files_cleaned_that_were_saved_later": sum(not r["saved_before_the_harness_left_them_out"] for r in rows),
        "records_in_the_cleaned_files": sum(r["records"] for r in rows),
        "records_with_a_block": sum(r["records_with_a_block"] for r in rows), "blocks_removed": dict(kinds),
        "blocks_left_in_any_file": left,
        "check": "Each cleaned file was written beside its original and read back. Every record had to equal the "
                 "original in every field but the thinking blocks, in the same order, before the original was "
                 "replaced. The request and response tables were rebuilt before and after, and are equal.",
        "files": rows})
    print(f"{len(rows)} files cleaned of {sum(checked.values())} checked, {sum(kinds.values())} blocks removed "
          f"from {sum(r['records_with_a_block'] for r in rows)} records, {left} left")


if __name__ == "__main__":
    main()
