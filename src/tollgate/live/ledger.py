"""Append-only spend ledger, and the rule that decides whether a chunk may be sent.

One JSON line per event:

  estimate   written before anything is sent, with the projected and the worst-case cost
  submitted  the batch id that came back
  actual     what the chunk cost, computed from the usage fields of its results
  void       nothing was charged, because nothing was created

A chunk with an estimate and no actual or void line is in flight. The estimate line is also the record of
the intent to submit, so a crash at any moment leaves a trace that the next run can resolve.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime
from pathlib import Path


class CapExceeded(RuntimeError):
    """Sending this would break the gate's spending cap, so it was not sent."""


@dataclass(frozen=True)
class Entry:
    time: str
    gate: str
    kind: str
    chunk: str
    run: str
    arm: str
    family: str
    mode: str
    requests: int
    usd: float | None
    worst_usd: float | None
    batch_id: str | None
    note: str


@dataclass
class ChunkState:
    estimate: Entry
    batch_id: str | None = None
    closed: Entry | None = None


def append_line(file: Path, line: str) -> None:
    """Write one line and force it to disk before returning. A torn last line is closed off first."""
    file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(file, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        size = os.fstat(fd).st_size
        torn = size > 0 and os.pread(fd, 1, size - 1) != b"\n"
        data = (b"\n" if torn else b"") + line.encode() + b"\n"
        if os.write(fd, data) != len(data):
            raise OSError(f"short write to {file.name}")
        os.fsync(fd)
    finally:
        os.close(fd)


def gates_in(file: Path) -> list[str]:
    """Every gate that has written to a ledger file, in order of first appearance."""
    lines = file.read_text().splitlines() if file.exists() else []
    seen = [match.group(1) for line in lines if (match := re.search(r'"gate": "([^"]+)"', line))]
    return list(dict.fromkeys(seen))


class Ledger:
    def __init__(self, file: Path, gate: str, cap: float, now: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.file, self.gate, self.cap, self._now = Path(file), gate, cap, now
        self.torn_lines = 0
        self.chunks: dict[str, ChunkState] = {}
        self.known_batches: set[str] = set()  # from every gate, so no batch is ever adopted twice
        for line in self.file.read_text().splitlines() if self.file.exists() else []:
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                # A crash cut this line short. Every step is safe to repeat without it: a lost estimate was
                # never sent, a lost batch id is found by reconciling, a lost charge is counted again from
                # the saved results.
                self.torn_lines += bool(line.strip())
                continue
            entry = Entry(**{f.name: raw[f.name] for f in fields(Entry)})
            if entry.batch_id:
                self.known_batches.add(entry.batch_id)
            if entry.gate == gate:
                self._apply(entry)

    def _apply(self, entry: Entry) -> None:
        state = self.chunks.get(entry.chunk)
        if entry.kind == "estimate":
            if state is not None:
                raise ValueError(f"{entry.chunk} already has an estimate")
            self.chunks[entry.chunk] = ChunkState(entry)
            return
        if state is None or state.closed is not None:
            raise ValueError(f"{entry.chunk}: {entry.kind} without an open estimate")
        if entry.kind == "submitted":
            if state.batch_id is not None:
                raise ValueError(f"{entry.chunk} already has batch {state.batch_id}")
            state.batch_id = entry.batch_id
            self.known_batches.add(entry.batch_id)
        elif entry.kind in ("actual", "void"):
            state.closed = entry
        else:
            raise ValueError(f"unknown ledger entry {entry.kind!r}")

    def _append(self, entry: Entry) -> None:
        # Check the transition on a copy of the state first, so an invalid line never reaches the file.
        before = self.chunks.get(entry.chunk)
        saved = None if before is None else ChunkState(before.estimate, before.batch_id, before.closed)
        self._apply(entry)
        try:
            append_line(self.file, json.dumps(asdict(entry)))
        except OSError:
            if saved is None:
                del self.chunks[entry.chunk]
            else:
                self.chunks[entry.chunk] = saved
            raise

    def _follow_up(self, chunk: str, kind: str, usd: float | None, batch_id: str | None, note: str,
                   requests: int | None = None) -> None:
        if chunk not in self.chunks:
            raise ValueError(f"{chunk}: {kind} without an open estimate")
        state = self.chunks[chunk]
        e = state.estimate
        self._append(Entry(self._now().isoformat(), self.gate, kind, chunk, e.run, e.arm, e.family, e.mode,
                           e.requests if requests is None else requests, usd, None, batch_id or state.batch_id, note))

    # What has been spent, and what may still be charged.

    @property
    def actual_usd(self) -> float:
        return sum(s.closed.usd for s in self.chunks.values() if s.closed is not None and s.closed.usd)

    @property
    def in_flight(self) -> dict[str, ChunkState]:
        return {name: s for name, s in self.chunks.items() if s.closed is None}

    def started(self, run: str) -> bool:
        """True once anything of this run was sent and not found to have never existed."""
        return any(s.estimate.run == run and not (s.closed and s.closed.kind == "void") for s in self.chunks.values())

    @property
    def in_flight_usd(self) -> float:
        return sum(s.estimate.usd for s in self.in_flight.values())

    @property
    def in_flight_worst_usd(self) -> float:
        return sum(s.estimate.worst_usd for s in self.in_flight.values())

    def refusal(self, usd: float, worst_usd: float) -> str | None:
        """Why a chunk may not be sent now, or None if it may.

        The first rule is the gate's: spent + projected in flight + projected next <= cap. A projection can
        be too low, so the second rule asks the same of the worst case, where every response runs to
        max_tokens. With both, no outcome of anything sent can cross the cap.
        """
        rules = (("projected", self.in_flight_usd, usd), ("worst-case", self.in_flight_worst_usd, worst_usd))
        for label, flying, following in rules:
            total = self.actual_usd + flying + following
            if total > self.cap:
                return (f"${self.actual_usd:.2f} spent + ${flying:.2f} {label} in flight + ${following:.2f} "
                        f"{label} next = ${total:.2f}, over the ${self.cap:.2f} cap")
        return None

    # The four events.

    def estimate(self, chunk: str, *, run: str, arm: str, family: str, mode: str, requests: int, usd: float,
                 worst_usd: float, note: str = "") -> None:
        reason = self.refusal(usd, worst_usd)
        if reason:
            raise CapExceeded(f"{chunk} not sent: {reason}")
        self._append(Entry(self._now().isoformat(), self.gate, "estimate", chunk, run, arm, family, mode, requests,
                           usd, worst_usd, None, note))

    def submitted(self, chunk: str, batch_id: str, note: str = "") -> None:
        self._follow_up(chunk, "submitted", None, batch_id, note)

    def actual(self, chunk: str, usd: float, requests: int, note: str = "") -> None:
        self._follow_up(chunk, "actual", usd, None, note, requests)

    def void(self, chunk: str, note: str) -> None:
        self._follow_up(chunk, "void", 0.0, None, note, 0)
