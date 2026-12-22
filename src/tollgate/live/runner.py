"""Send a run's requests, survive a crash at any point, and never pay for the same work twice.

The order of writes for a batch is fixed: the request list, the ledger estimate, the API call, the batch id,
the raw results, the charge. The API has no idempotency key and no batch label, so the one dangerous moment
is between the call and the batch id. An estimate without a batch id marks it. `reconcile` then looks for the
batch in the workspace's own list before anything else is sent.
"""

from __future__ import annotations

import json
import math
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

import pandas as pd

from tollgate.live.api import Api, NotCreated, OutcomeUnknown, Timed, Unavailable
from tollgate.live.build import Projection, Projector, Spec, request_params, request_row, run_specs
from tollgate.live.config import Config
from tollgate.live.costs import response_costs
from tollgate.live.ledger import CapExceeded, Ledger, append_line
from tollgate.live.store import Store

SHORT = {"mmlu_pro": "mmlu", "livecodebench": "code"}
CLOCK_SKEW = timedelta(minutes=10)
SMALLEST_PART = 10
SILENT_POLLS = 40  # more than an hour at the longest wait


class NeedsAttention(RuntimeError):
    """The harness cannot decide this safely by itself. Nothing more is sent."""


@dataclass(frozen=True)
class Group:
    """Requests still to be sent for one arm and family, with their price."""

    arm: str
    family: str
    specs: list[Spec]
    projection: Projection


class Runner:
    def __init__(self, config: Config, api: Api | None, ledger: Ledger, store: Store, manifest: pd.DataFrame,
                 prompts: Mapping[str, str], tokens_per_char: dict | None = None, *,
                 sleep: Callable[[float], None] = time.sleep, say: Callable[[str], None] = print):
        self.config, self.api, self.ledger, self.store = config, api, ledger, store
        self.manifest, self.prompts, self.tokens_per_char = manifest, prompts, tokens_per_char or {}
        self.sleep, self.say = sleep, say
        self._sent: dict[str, list[str]] = {}
        self._read: dict[str, list[tuple[str, str, int]]] = {}

    # What is done, what is out, and what is left.

    def _outcomes(self) -> tuple[set[str], set[str], Counter, dict]:
        """Ids answered, ids in flight, failed attempts per id, and output tokens seen per (arm, family)."""
        done, out, failed, measured = set(), set(), Counter(), defaultdict(list)
        for chunk, state in self.ledger.chunks.items():
            if state.closed is None:
                out.update(self._sent_ids(chunk))
            elif state.closed.kind == "actual":
                for custom_id, kind, tokens in self._closed_results(chunk):
                    if kind == "succeeded":
                        done.add(custom_id)
                        measured[state.estimate.arm, state.estimate.family].append(tokens)
                    else:
                        failed[custom_id] += 1
        return done, out, failed, dict(measured)

    def _sent_ids(self, chunk: str) -> list[str]:
        """A saved request list never changes, so it is read once."""
        if chunk not in self._sent:
            self._sent[chunk] = [r["custom_id"] for r in self.store.requests(chunk)]
        return self._sent[chunk]

    def _closed_results(self, chunk: str) -> list[tuple[str, str, int]]:
        """(custom_id, result type, output tokens) for a charged chunk. It never changes, so it is read once."""
        if chunk not in self._read:
            if self.store.has_raw(chunk):
                self._read[chunk] = [(x["custom_id"], x["result"]["type"],
                                      x["result"].get("message", {}).get("usage", {}).get("output_tokens", 0))
                                     for x in self.store.results(chunk)]
            else:
                self._read[chunk] = [(custom_id, "lost", 0) for custom_id in self._sent_ids(chunk)]
        return self._read[chunk]

    def plan(self, run: str, hold: Mapping[str, int] | None = None) -> list[Group]:
        """What the run still has to send, cheapest per request first, priced with the latest measurements.

        `hold` maps an arm to how many tasks of each family it may answer for now, so that its first answers can
        be looked at before the rest is paid for.
        """
        done, out, failed, _ = self._outcomes()
        waiting, place = defaultdict(list), Counter()
        for spec in run_specs(self.config, run, self.manifest):
            place[spec.arm, spec.family] += 1
            if place[spec.arm, spec.family] > (hold or {}).get(spec.arm, math.inf):
                continue
            if spec.custom_id not in done | out and failed[spec.custom_id] < self.config.batch["max_attempts"]:
                waiting[spec.arm, spec.family].append(spec)
        groups = [Group(arm, family, specs, self._price(arm, family, specs, run))
                  for (arm, family), specs in waiting.items()]
        return sorted(groups, key=lambda g: g.projection.usd / g.projection.requests)

    def _price(self, arm: str, family: str, specs: list[Spec], run: str) -> Projection:
        projector = Projector(self.config, self.tokens_per_char, self._outcomes()[3])
        return projector.project(arm, family, [len(self.prompts[s.task_id]) for s in specs],
                                 batch=self.config.runs[run].mode == "batch")

    def gave_up(self, run: str) -> list[str]:
        """Requests that failed on every allowed attempt."""
        done, out, failed, _ = self._outcomes()
        wanted = {s.custom_id for s in run_specs(self.config, run, self.manifest)}
        limit = self.config.batch["max_attempts"]
        return sorted(c for c in wanted - done - out if failed[c] >= limit)

    def progress(self, run: str) -> dict[str, int]:
        done, out, _, _ = self._outcomes()
        wanted = {s.custom_id for s in run_specs(self.config, run, self.manifest)}
        counts = {"wanted": len(wanted), "answered": len(wanted & done), "in_flight": len(wanted & out),
                  "gave_up": len(self.gave_up(run))}
        return counts | {"left": counts["wanted"] - counts["answered"] - counts["in_flight"] - counts["gave_up"]}

    def _rows(self, specs: list[Spec]) -> list[dict]:
        failed = self._outcomes()[2]
        return [request_row(self.config, s, self.prompts[s.task_id], failed[s.custom_id] + 1) for s in specs]

    def _params(self, spec: Spec) -> dict:
        return request_params(self.config, self.config.arms[spec.arm], spec.family, self.prompts[spec.task_id])

    # Money: from saved results to one ledger line.

    def settle(self, chunk: str) -> None:
        """Charge a chunk once, from its saved results. Safe to repeat after a crash."""
        sent = {r["custom_id"]: r for r in self.store.requests(chunk)}
        seen = Counter(line["custom_id"] for line in self.store.results(chunk))
        if seen != Counter(sent.keys()):
            raise NeedsAttention(f"{chunk}: the results do not match the requests that were sent "
                                 f"({len(set(seen) & set(sent))} of {len(sent)} ids in common)")
        batch = self.ledger.chunks[chunk].estimate.mode == "batch"
        usd, kinds, invalid = 0.0, Counter(), None
        for line in self.store.results(chunk):
            result = line["result"]
            kinds[result["type"]] += 1
            if result["type"] == "succeeded":
                usd += response_costs(self.config, sent[line["custom_id"]]["model"], result["message"], batch=batch)[1]
            elif result["type"] == "errored":
                error = result["error"].get("error", result["error"])
                if error.get("type") == "invalid_request_error":
                    invalid = f"{line['custom_id']}: {error.get('message')}"
        self.ledger.actual(chunk, usd, kinds["succeeded"], ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())))
        self.say(f"  {chunk}: ${usd:.4f} for {', '.join(f'{n} {k}' for k, n in sorted(kinds.items()))}")
        if invalid:
            # The same request would fail again, and a spending limit set in the Console looks like this too.
            raise NeedsAttention(f"the API rejected a request in {chunk}. {invalid}")

    # Batches.

    def reconcile(self) -> None:
        """Resolve every batch estimate that has no batch id, by looking for the batch itself."""
        for chunk, state in list(self.ledger.in_flight.items()):
            if state.estimate.mode != "batch" or state.batch_id is not None:
                continue
            waited, settle = 0.0, self.config.batch["settle_seconds"]
            while True:
                found = self._unclaimed_batches(state.estimate)
                if len(found) == 1:
                    self.ledger.submitted(chunk, found[0], "found in the workspace after an interrupted submit")
                    self.say(f"  {chunk}: found its batch {found[0]}, not sending it again")
                    break
                if len(found) > 1:
                    raise NeedsAttention(f"{chunk}: {len(found)} unclaimed batches could be this one: {found}")
                if waited >= settle:
                    self.ledger.void(chunk, "no such batch in the workspace, so it was never created")
                    self.say(f"  {chunk}: was never created")
                    break
                self.sleep(self.config.batch["poll_seconds"])
                waited += self.config.batch["poll_seconds"]

    def _unclaimed_batches(self, estimate) -> list[str]:
        """Batches this ledger does not know, made since the estimate, holding the same number of requests."""
        since = datetime.fromisoformat(estimate.time) - CLOCK_SKEW
        found = []
        for batch in self.api.list_batches():
            if datetime.fromisoformat(batch["created_at"]) < since:
                break
            if batch["id"] not in self.ledger.known_batches \
                    and sum(batch["request_counts"].values()) == estimate.requests:
                found.append(batch["id"])
        return found

    def submit(self, run: str, group: Group, specs: list[Spec]) -> None:
        problem = self.store.disk_problem()
        if problem:
            raise NeedsAttention(problem)
        stem = f"{run}-{group.arm}-{SHORT.get(group.family, group.family)}"
        chunk = f"{stem}-{sum(c.rsplit('-', 1)[0] == stem for c in self.ledger.chunks):02d}"
        price = self._price(group.arm, group.family, specs, run)
        self.store.save_requests(chunk, self._rows(specs))
        self.ledger.estimate(chunk, run=run, arm=group.arm, family=group.family, mode="batch", requests=len(specs),
                             usd=price.usd, worst_usd=price.worst_usd, note=f"output tokens: {price.basis}")
        try:
            batch = self.api.create_batch([{"custom_id": s.custom_id, "params": self._params(s)} for s in specs])
        except NotCreated as err:
            self.ledger.void(chunk, f"refused: {err}")
            if not err.retryable:
                raise NeedsAttention(f"{chunk} was refused. {err}") from err
            self.say(f"  {chunk}: {err}, trying again later")
            return
        except OutcomeUnknown as err:
            self.say(f"  {chunk}: no answer ({err}), looking for the batch before going on")
            self.reconcile()
            return
        self.ledger.submitted(chunk, batch["id"])
        self.say(f"  {chunk}: sent {len(specs)} requests as {batch['id']}, projected ${price.usd:.4f}")

    def collect(self) -> int:
        """Download and charge every batch that has ended."""
        settled = 0
        for chunk, state in list(self.ledger.in_flight.items()):
            if state.estimate.mode != "batch" or state.batch_id is None:
                continue
            if not self.store.has_raw(chunk):
                if self.api.get_batch(state.batch_id)["processing_status"] != "ended":
                    continue
                self.store.save_raw(chunk, self.api.batch_results(state.batch_id))
            self.settle(chunk)
            settled += 1
        return settled

    def _room(self, projection: Projection, stops_at_cap: bool) -> tuple[int, str | None]:
        """How many of these requests may go now, and why not all of them.

        If the worst case of the group does not fit, a smaller part may go, and the rest waits until the real
        cost of what is out replaces its worst case. The part itself always satisfies both rules. Unless the run
        may stop at the cap, the projection of the whole group must fit too, so no group is started in vain.
        """
        each_usd, each_worst = projection.usd / projection.requests, projection.worst_usd / projection.requests
        reason = self.ledger.refusal(projection.usd, projection.worst_usd)
        if reason is None:
            return projection.requests, None
        if self.ledger.refusal(projection.usd, 0.0) is not None and not stops_at_cap:
            return 0, reason
        left = self.ledger.cap - self.ledger.actual_usd - self.ledger.in_flight_worst_usd
        part = int(left / each_worst * (1 - 1e-9)) if left > 0 else 0
        if part < min(SMALLEST_PART, projection.requests) or self.ledger.refusal(part * each_usd, part * each_worst):
            return 0, reason
        return part, reason

    def _send_what_fits(self, run: str, hold: Mapping[str, int] | None) -> tuple[int, str | None]:
        """Send waiting chunks, cheapest first. The run's very first chunk goes alone, as a cheap test."""
        sent, limit = 0, self.config.batch["max_requests_per_chunk"]
        for group in self.plan(run, hold):
            for start in range(0, len(group.specs), limit):
                mine = [s for s in self.ledger.chunks.values() if s.estimate.run == run]
                if not any(s.closed and s.closed.kind == "actual" for s in mine) and any(not s.closed for s in mine):
                    return sent, "waiting for the first chunk to come back clean"
                specs = group.specs[start:start + limit]
                count, reason = self._room(self._price(group.arm, group.family, specs, run),
                                           self.config.runs[run].stops_at_cap)
                if count:
                    self.submit(run, group, specs[:count])
                    sent += 1
                if count < len(specs):
                    return sent, reason
        return sent, None

    def run_batches(self, run: str, max_seconds: float = float("inf"), hold: Mapping[str, int] | None = None) -> bool:
        """Send, wait, and collect until every request of the run has an answer or has used its attempts.

        False means that `max_seconds` passed first. Batches in flight are safe, the next call picks them up.
        """
        self._refuse_if_the_whole_run_does_not_fit(run)
        shortest, longest = self.config.batch["poll_seconds"], self.config.batch["poll_seconds_max"]
        delay, waited, silent = shortest, 0.0, 0
        while True:
            try:
                self.reconcile()
                settled = self.collect()
                sent, blocked = self._send_what_fits(run, hold)
            except Unavailable as err:
                silent += 1
                if silent >= SILENT_POLLS:
                    raise NeedsAttention(f"no answer from the API {silent} times in a row ({err}). Nothing is lost, "
                                         "the same command goes on from here") from err
                self.say(f"  the API is not answering ({err}), waiting")
                settled = sent = 0
            else:
                silent = 0
                if not self.ledger.in_flight and not self.plan(run, hold):
                    return True
                if not self.ledger.in_flight and not sent and blocked:
                    raise CapExceeded(f"run {run} stopped: {blocked}")
            delay = shortest if settled or sent else min(delay * 1.5, longest)
            if waited + delay > max_seconds:
                return False
            self.sleep(delay)
            waited += delay

    def _record_plan(self, run: str, plan: list[Group]) -> None:
        """Keep what the run was expected to cost before it started, to compare with what it did cost."""
        for g in plan:
            append_line(self.store.plans_file, json.dumps(
                {"time": datetime.now(UTC).isoformat(timespec="seconds"), "gate": self.ledger.gate, "run": run,
                 "arm": g.arm, "family": g.family, "requests": g.projection.requests, "usd": g.projection.usd,
                 "basis": g.projection.basis}))

    def _refuse_if_the_whole_run_does_not_fit(self, run: str) -> None:
        """A run that would be cut off half way is worth less than no run, so this is checked before starting.

        A run that has already started goes on under the per-chunk rules, so that what it paid for is collected.
        P1 is the exception (`stops_at_cap`). Each of its groups is worth having alone, and right after the smoke
        test the dearest one is priced from a single answer, which is too little to call the whole run off.
        """
        if self.ledger.started(run):
            return
        plan = self.plan(run)
        self._record_plan(run, plan)
        rest = sum(g.projection.usd for g in plan)
        total = self.ledger.actual_usd + self.ledger.in_flight_usd + rest
        if total > self.ledger.cap and not self.config.runs[run].stops_at_cap:
            raise CapExceeded(f"run {run} not started: ${self.ledger.actual_usd:.2f} spent + "
                              f"${self.ledger.in_flight_usd:.2f} in flight + ${rest:.2f} projected for the run "
                              f"= ${total:.2f}, over the ${self.ledger.cap:.2f} cap")

    # One request at a time.

    def run_single(self, run: str) -> None:
        """The smoke test and the latency probe. Every request has its own ledger lines."""
        self._close_interrupted_requests()
        self._refuse_if_the_whole_run_does_not_fit(run)
        mode = self.config.runs[run].mode
        call = self.api.stream if mode == "stream" else self.api.create
        while True:
            left = [(g, s) for g in self.plan(run) for s in g.specs]
            if not left:
                return
            if mode == "stream":
                # All arms answer a task back to back, so a slow minute on the network hits them all alike.
                left.sort(key=lambda pair: (pair[1].family != "mmlu_pro", pair[1].task_index))
            for group, spec in left:
                self._one(run, group, spec, mode, call)

    def _one(self, run: str, group: Group, spec: Spec, mode: str, call: Callable[[dict], Timed]) -> None:
        problem = self.store.disk_problem()
        if problem:
            raise NeedsAttention(problem)
        price = self._price(group.arm, group.family, [spec], run)
        rows, delay = self._rows([spec]), 2.0
        for _ in range(6):
            chunk = f"{spec.custom_id}-{sum(c.rsplit('-', 1)[0] == spec.custom_id for c in self.ledger.chunks):02d}"
            self.store.save_requests(chunk, rows)
            self.ledger.estimate(chunk, run=run, arm=spec.arm, family=spec.family, mode=mode, requests=1,
                                 usd=price.usd, worst_usd=price.worst_usd, note=f"output tokens: {price.basis}")
            started = datetime.now(UTC).isoformat()
            try:
                answer = call(self._params(spec))
            except NotCreated as err:
                self.ledger.void(chunk, f"refused: {err}")
                if not err.retryable:
                    raise NeedsAttention(f"{spec.custom_id} was refused. {err}") from err
                self.say(f"  {spec.custom_id}: {err}, waiting {delay:.0f} s")
                self.sleep(delay)
                delay *= 2
                continue
            except OutcomeUnknown as err:
                self._book_unknown(chunk, str(err))
                return
            timing = {k: v for k, v in asdict(answer).items() if k != "message"}
            line = {"custom_id": spec.custom_id, "result": {"type": "succeeded", "message": answer.message},
                    "client": {"started_at": started, **timing}}
            self.store.save_raw(chunk, [json.dumps(line).encode() + b"\n"])
            self.settle(chunk)
            return
        raise NeedsAttention(f"{spec.custom_id}: the API kept refusing, stopping here")

    def _book_unknown(self, chunk: str, why: str) -> None:
        """A lost answer may have been billed and cannot be looked up, so the most it could cost is booked."""
        worst = self.ledger.chunks[chunk].estimate.worst_usd
        self.ledger.actual(chunk, worst, 0, f"answer lost ({why}), booked at its worst case")
        self.say(f"  {chunk}: answer lost ({why}), booked at its worst case, ${worst:.4f}")

    def _close_interrupted_requests(self) -> None:
        for chunk, state in list(self.ledger.in_flight.items()):
            if state.estimate.mode != "batch":
                if self.store.has_raw(chunk):
                    self.settle(chunk)
                else:
                    self._book_unknown(chunk, "the program stopped while waiting")
