"""Files under data/live. Every write is atomic: a file is either complete or absent."""

from __future__ import annotations

import fcntl
import gzip
import json
import os
import shutil
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from tollgate.live.config import LIVE_DATA

MIN_FREE_BYTES = 3e9  # Shaurya's limit of Dec 23. It was 2 GB before
THINKING = ("thinking", "redacted_thinking")


class Busy(RuntimeError):
    """Another live run holds the lock."""


def without_thinking(blocks: Iterable[bytes]) -> Iterator[bytes]:
    """The lines of a results file without the thinking blocks. This project never stores a model's reasoning.

    How many tokens the thinking took is in the usage fields, which stay.
    """
    rest = b""
    for block in blocks:
        *lines, rest = (rest + block).split(b"\n")
        yield from map(_strip, lines)
    if rest:
        yield _strip(rest)


def _strip(line: bytes) -> bytes:
    if not line.strip():
        return b""
    row = json.loads(line)
    message = row["result"].get("message")
    if message:
        message["content"] = [b for b in message["content"] if b["type"] not in THINKING]
    return json.dumps(row).encode() + b"\n"


class Store:
    """Request and result files are kept per gate, so a later gate can never overwrite an earlier one's."""

    def __init__(self, gate: str, root: Path = LIVE_DATA):
        self.root, self.gate = Path(root), gate
        self.ledger_file = self.root / "ledger.jsonl"
        self.tables = self.root / "tables"
        self.plans_file = self.root / "plans.jsonl"

    def requests_file(self, chunk: str) -> Path:
        return self.root / "requests" / self.gate / f"{chunk}.jsonl.gz"

    def raw_file(self, chunk: str) -> Path:
        return self.root / "raw" / self.gate / f"{chunk}.jsonl.gz"

    def _write(self, file: Path, blocks: Iterable[bytes]) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        part = file.with_name(file.name + ".part")
        with open(part, "wb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
                for block in blocks:
                    f.write(block)
            raw.flush()
            os.fsync(raw.fileno())
        os.replace(part, file)

    def save_requests(self, chunk: str, rows: list[dict]) -> None:
        self._write(self.requests_file(chunk), (json.dumps(r).encode() + b"\n" for r in rows))

    def save_raw(self, chunk: str, blocks: Iterable[bytes]) -> None:
        self._write(self.raw_file(chunk), without_thinking(blocks))

    def requests(self, chunk: str) -> list[dict]:
        with gzip.open(self.requests_file(chunk)) as f:
            return [json.loads(line) for line in f]

    def results(self, chunk: str) -> Iterator[dict]:
        with gzip.open(self.raw_file(chunk)) as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)

    def has_raw(self, chunk: str) -> bool:
        return self.raw_file(chunk).exists()

    def free_bytes(self) -> int:
        self.root.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.root).free

    def disk_problem(self) -> str | None:
        """A full disk could lose the record of a paid batch, so nothing is sent when space is short."""
        free = self.free_bytes()
        if free >= MIN_FREE_BYTES:
            return None
        return f"only {free / 1e9:.1f} GB is free and {MIN_FREE_BYTES / 1e9:.0f} GB is needed"

    @contextmanager
    def lock(self):
        """One paid run at a time, so two processes cannot both pass the same cap check."""
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / ".lock", "w") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as err:
                raise Busy("another live run is in progress") from err
            yield
