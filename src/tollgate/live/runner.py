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
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta

import pandas as pd

from tollgate.live.api import Api, NotCreated, OutcomeUnknown, Timed, Unavailable
from tollgate.live.build import Projection, Projector, Spec, request_params, request_row, run_specs
from tollgate.live.config import Config
from tollgate.live.costs import response_costs
from tollgate.live.ledger import CapExceeded, Ledger, append_line, gates_in
from tollgate.live.store import Store

SHORT = {"mmlu_pro": "mmlu", "livecodebench": "code"}
CLOCK_SKEW = timedelta(minutes=10)
SMALLEST_PART = 10
SILENT_POLLS = 40  # more than an hour at the longest wait


class NeedsAttention(RuntimeError):
    """The harness cannot decide this safely by itself. Nothing more is sent."""


@dataclass(frozen=True)
class Group:
    """Requests still to be sent for one arm and family of one block, with their price."""

    arm: str
    family: str
    specs: list[Spec]
    projection: Projection
    block: int = 1


@dataclass(frozen=True)
class Ended:
    """How one request of a charged chunk came back."""

    custom_id: str
    kind: str  # succeeded, errored, expired, canceled, or lost
    output_tokens: int
    stop_reason: str | None


def measured_elsewhere(config: Config, store: Store) -> dict[tuple[str, str, str], list[int]]:
    """Output tokens per (arm, family, wording) from answers that other gates paid for, so that no gate starts from
    guesses."""
    pooled = defaultdict(list)
    for gate in gates_in(store.ledger_file):
        if gate != store.gate:
            runner = Runner(config, None, Ledger(store.ledger_file, gate, math.inf), Store(gate, store.root),
                            pd.DataFrame(), {})
            for (run, arm, family), tokens in runner._outcomes()[3].items():
                if run in config.runs and config.runs[run].max_tokens is None:
                    pooled[arm, family, config.prompt_of(run, family)] += tokens
    return dict(pooled)


class Runner:
    def __init__(self, config: Config, api: Api | None, ledger: Ledger, store: Store, manifest: pd.DataFrame,
                 prompts: Mapping[str, Mapping[str, str]], tokens_per_char: dict | None = None, *,
                 measured_before: Mapping[tuple[str, str, str], list[int]] | None = None,
                 sleep: Callable[[float], None] = time.sleep, say: Callable[[str], None] = print):
        """`prompts` holds the text of each task per wording. `measured_before` holds the output tokens that earlier
        gates saw per (arm, family, wording)."""
        self.config, self.api, self.ledger, self.store = config, api, ledger, store
        self.manifest, self.prompts, self.tokens_per_char = manifest, prompts, tokens_per_char or {}
        self.measured_before = measured_before or {}
        self.sleep, self.say = sleep, say
        self._stopped: str | None = None  # the first answer that rules out sending more, such as a spending limit
        self._sent: dict[str, list[str]] = {}
        self._read: dict[str, list[Ended]] = {}
        self._specs: dict[str, list[Spec]] = {}

    # What is done, what is out, and what is left.

    def _outcomes(self) -> tuple[set[str], set[str], Counter, dict]:
        """Ids answered, ids in flight, failed attempts per id, and output tokens seen per (run, arm, family)."""
        done, out, failed, measured = set(), set(), Counter(), defaultdict(list)
        for chunk, state in self.ledger.chunks.items():
            if state.closed is None:
                out.update(self._sent_ids(chunk))
            elif state.closed.kind == "actual":
                e = state.estimate
                for r in self._closed_results(chunk):
                    if r.kind == "succeeded":
                        done.add(r.custom_id)
                        measured[e.run, e.arm, e.family].append(r.output_tokens)
                    else:
                        failed[r.custom_id] += 1
        return done, out, failed, dict(measured)

    def measured_output(self, run: str) -> dict[tuple[str, str], list[int]]:
        """Output tokens per (arm, family) of every answer given to the run's wording under its limit, in any gate."""
        limit, pooled = self.config.runs[run].max_tokens, defaultdict(list)
        if limit is None:
            for (arm, family, prompt), tokens in self.measured_before.items():
                if prompt == self.config.prompt_of(run, family):
                    pooled[arm, family] += tokens
        for (name, arm, family), tokens in self._outcomes()[3].items():
            if name in self.config.runs and self.config.runs[name].max_tokens == limit and self.config.prompt_of(
                    name, family) == self.config.prompt_of(run, family):
                pooled[arm, family] += tokens
        return dict(pooled)

    def text(self, spec: Spec) -> str:
        return self.prompts[spec.prompt][spec.task_id]

    def specs(self, run: str) -> list[Spec]:
        """Every answer the run wants. A run that asks again wants what the other runs left cut off, in its wording."""
        mine = self.config.runs[run]
        if mine.cut_off_in:
            cut = {r.custom_id for other in mine.cut_off_in for r in self._ended(other)
                   if r.stop_reason == "max_tokens"}
            return [replace(s, run=run, block=1) for other in mine.cut_off_in for s in self.specs(other)
                    if s.custom_id in cut and s.arm in mine.arms and s.prompt == self.config.prompt_of(run, s.family)]
        if run not in self._specs:
            self._specs[run] = run_specs(self.config, run, self.manifest)
        return self._specs[run]

    def _ended(self, run: str) -> list[Ended]:
        return [r for chunk, state in self.ledger.chunks.items()
                if state.estimate.run == run and state.closed and state.closed.kind == "actual"
                for r in self._closed_results(chunk)]

    def _sent_ids(self, chunk: str) -> list[str]:
        """A saved request list never changes, so it is read once."""
        if chunk not in self._sent:
            self._sent[chunk] = [r["custom_id"] for r in self.store.requests(chunk)]
        return self._sent[chunk]

    def _closed_results(self, chunk: str) -> list[Ended]:
        """The results of a charged chunk. They never change, so they are read once."""
        if chunk not in self._read:
            if self.store.has_raw(chunk):
                self._read[chunk] = [Ended(x["custom_id"], x["result"]["type"],
                                           x["result"].get("message", {}).get("usage", {}).get("output_tokens", 0),
                                           x["result"].get("message", {}).get("stop_reason"))
                                     for x in self.store.results(chunk)]
            else:
                self._read[chunk] = [Ended(custom_id, "lost", 0, None) for custom_id in self._sent_ids(chunk)]
        return self._read[chunk]

    def plan(self, run: str, hold: Mapping[str, int] | None = None) -> list[Group]:
        """What the run still has to send, block by block, cheapest per request first, at the latest prices.

        `hold` maps an arm to how many tasks of each family it may answer for now, so that its first answers can
        be looked at before the rest is paid for.
        """
        done, out, failed, _ = self._outcomes()
        busy, waiting, place = done | out, defaultdict(list), Counter()
        for spec in self.specs(run):
            place[spec.arm, spec.family] += 1
            if place[spec.arm, spec.family] > (hold or {}).get(spec.arm, math.inf):
                continue
            if spec.custom_id not in busy and failed[spec.custom_id] < self.config.batch["max_attempts"]:
                waiting[spec.block, spec.arm, spec.family].append(spec)
        projector = self.projector(run)
        groups = [Group(arm, family, specs, self._price(arm, family, specs, run, projector), block)
                  for (block, arm, family), specs in waiting.items()]
        return sorted(groups, key=lambda g: (g.block, g.projection.usd / g.projection.requests))

    def projector(self, run: str, multiplier: float | None = None) -> Projector:
        return Projector(self.config.for_run(run), self.tokens_per_char, self.measured_output(run), multiplier)

    def _price(self, arm: str, family: str, specs: list[Spec], run: str,
               projector: Projector | None = None) -> Projection:
        return (projector or self.projector(run)).project(
            arm, family, [len(self.text(s)) for s in specs], batch=self.config.runs[run].mode == "batch")

    def gave_up(self, run: str) -> list[str]:
        """Requests that failed on every allowed attempt."""
        done, out, failed, _ = self._outcomes()
        wanted = {s.custom_id for s in self.specs(run)}
        limit = self.config.batch["max_attempts"]
        return sorted(c for c in wanted - done - out if failed[c] >= limit)

    def progress(self, run: str) -> dict[str, int]:
        done, out, _, _ = self._outcomes()
        wanted = {s.custom_id for s in self.specs(run)}
        counts = {"wanted": len(wanted), "answered": len(wanted & done), "in_flight": len(wanted & out),
                  "gave_up": len(self.gave_up(run))}
        return counts | {"left": counts["wanted"] - counts["answered"] - counts["in_flight"] - counts["gave_up"]}

    def block_counts(self, run: str) -> list[dict]:
        """What came back so far, for each block and arm of a run. A refusal and a cut-off answer are answers."""
        block = {s.custom_id: s.block for s in self.specs(run)}
        gave_up, counts = set(self.gave_up(run)), defaultdict(Counter)
        arm = {s.custom_id: s.arm for s in self.specs(run)}
        for r in self._ended(run):
            if r.custom_id in block:
                c = counts[block[r.custom_id], arm[r.custom_id]]
                c["answers"] += r.kind == "succeeded"
                c["refused"] += r.stop_reason == "refusal"
                c["cut_off"] += r.stop_reason == "max_tokens"
                c["failed_requests"] += r.kind != "succeeded"
        for custom_id in gave_up:
            counts[block[custom_id], arm[custom_id]]["gave_up"] += 1
        names = ("answers", "refused", "cut_off", "failed_requests", "gave_up")
        order = {a: i for i, a in enumerate(self.config.arms)}
        return [{"run": run, "block": b, "arm": a, **{n: counts[b, a][n] for n in names}}
                for b, a in sorted(counts, key=lambda k: (k[0], order[k[1]]))]

    def _chunks_of(self, run: str) -> list[tuple[str, Spec, bool, list[Ended]]]:
        """The run's chunks that still count: name, one of its requests, whether it is out, and what came back."""
        wanted, found = {s.custom_id: s for s in self.specs(run)}, []
        for chunk, state in self.ledger.chunks.items():
            if state.estimate.run != run or (state.closed and state.closed.kind == "void"):
                continue
            first = wanted.get(self._sent_ids(chunk)[0])
            if first is not None:  # an arm that was dropped from the run no longer counts
                found.append((chunk, first, state.closed is None, self._closed_results(chunk) if state.closed else []))
        return found

    def refused_too_often(self, run: str) -> str | None:
        """A model that suddenly refuses an ordinary exam prompt is a change that a person has to look at.

        Two limits hold. No chunk may come back with more refusals than the limit allows, and no arm may collect more
        in a whole block. An arm's refusals are compared with all of its requests in the block, whether they are back
        or not, so the run stops as soon as the block is sure to break the limit. One refusal alone is never too
        many. A run of single requests tries something new, so it stops at the first refusal.
        """
        limit, over = self.config.batch["max_refused_share"], []
        if self.config.runs[run].mode != "batch":
            refused = [r.custom_id for r in self._ended(run) if r.stop_reason == "refusal"]
            return f"{', '.join(refused)} was refused in {run}. Nothing more is sent" if refused else None
        for chunk, _, _, results in self._chunks_of(run):
            refused = sum(r.stop_reason == "refusal" for r in results)
            if refused > max(1, limit * len(results)):
                over.append(f"{refused} of {len(results)} in {chunk}")
        size = Counter((s.block, s.arm) for s in self.specs(run))
        over += [f"{c['arm']} on {c['refused']} of {c['answers']} in block {c['block']}" for c in self.block_counts(run)
                 if c["refused"] > max(1, limit * size[c["block"], c["arm"]])]
        if not over:
            return None
        return f"refused more often than on {limit:.0%} in {run}: {', '.join(over)}. Nothing more is sent"

    def _refuse_what_is_never_sent(self, specs: list[Spec]) -> None:
        """The last look before anything leaves. The config already refuses such a run when it is loaded."""
        for why in {self.config.forbidden(s.arm, s.family, s.prompt) for s in specs} - {None}:
            raise NeedsAttention(f"not sent: {why}")

    def _rows(self, specs: list[Spec]) -> list[dict]:
        failed = self._outcomes()[2]
        return [request_row(self.config.for_run(s.run), s, self.text(s), failed[s.custom_id] + 1) for s in specs]

    def _params(self, spec: Spec) -> dict:
        config = self.config.for_run(spec.run)
        return request_params(config, config.arms[spec.arm], spec.family, self.text(spec))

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
            self._stopped = self._stopped or f"the API rejected a request in {chunk}. {invalid}"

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
        self._refuse_what_is_never_sent(specs)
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
                self._stopped = self._stopped or f"{chunk} was refused. {err}"
            else:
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

    def _open_groups(self, run: str, hold: Mapping[str, int] | None, last_block: float) -> list[Group]:
        """What may go out now: the first block that has not ended, unless it comes after the last one asked for."""
        groups, out = self.plan(run, hold), self._outcomes()[1]
        unfinished = {g.block for g in groups} | {s.block for s in self.specs(run) if s.custom_id in out}
        if not unfinished or min(unfinished) > last_block:
            return []
        problem = self._stopped or self.refused_too_often(run) or self.store.disk_problem()
        if problem and self.ledger.in_flight:
            return []  # what is out will be paid for, so it is collected before the run stops
        if problem:
            raise NeedsAttention(problem)
        return [g for g in groups if g.block == min(unfinished)]

    def _tested(self, run: str, group: Group) -> str:
        """Where the first requests of an arm and family stand in this block: "back", "out", or "not sent".

        Refusals are not looked at here. If there are too many, `refused_too_often` has already stopped the run.
        """
        mine = [(out, results) for _, s, out, results in self._chunks_of(run)
                if (s.block, s.arm, s.family) == (group.block, group.arm, group.family)]
        if any(r.kind == "succeeded" for _, results in mine for r in results):
            return "back"
        return "out" if any(out for out, _ in mine) else "not sent"

    def _goes_alone(self, run: str, group: Group) -> bool:
        """The run's very first chunk goes alone, as a cheap test. In some runs so does the first one of each arm and
        family."""
        back = {(s.arm, s.family) for _, s, _, results in self._chunks_of(run) if results}
        return not back or (self.config.runs[run].first_chunks_alone and (group.arm, group.family) not in back)

    def _send_what_fits(self, run: str, hold: Mapping[str, int] | None, last_block: float) -> tuple[int, str | None]:
        """Send waiting chunks, cheapest first.

        In every block an arm and family sends a small first chunk, and the rest only after that one is back.
        """
        sent, first, most = 0, self.config.batch["first_chunk"], self.config.batch["max_requests_per_chunk"]
        groups = self._open_groups(run, hold, last_block)
        tested = [self._tested(run, g) for g in groups]
        if "not sent" in tested and self._goes_alone(run, groups[tested.index("not sent")]):
            # Nothing else may be out beside it, so the groups that could send more wait too.
            groups, tested = [groups[tested.index("not sent")]], ["not sent"]
            if self.ledger.in_flight:
                return 0, "waiting to send a first chunk alone"
        for group, state in zip(groups, tested, strict=True):
            if state == "out":
                continue
            chunks = [group.specs[:first]] if state == "not sent" else [
                group.specs[i:i + most] for i in range(0, len(group.specs), most)]
            for specs in chunks:
                if self._stopped or self.store.disk_problem():
                    return sent, None  # `_open_groups` stops the run, once what is out has been collected
                count, reason = self._room(self._price(group.arm, group.family, specs, run),
                                           self.config.runs[run].stops_at_cap)
                # A part is sized by the mean worst case of its chunk. Its own first requests may be longer than
                # the mean, and the ledger would then refuse it and stop the run with a batch still out.
                while 0 < count < len(specs):
                    part = self._price(group.arm, group.family, specs[:count], run)
                    if self.ledger.refusal(part.usd, part.worst_usd) is None:
                        break
                    count = count - 1 if count > SMALLEST_PART else 0
                if count:
                    self.submit(run, group, specs[:count])
                    sent += 1
                if count < len(specs):
                    return sent, reason
        return sent, None

    def run_batches(self, run: str, max_seconds: float = float("inf"), hold: Mapping[str, int] | None = None,
                    last_block: float = float("inf")) -> bool:
        """Send, wait, and collect until every request of the run has an answer or has used its attempts.

        A block ends before the next one starts, so the answers always cover a prefix of the tasks on every arm.
        `last_block` stops after that block. False means that `max_seconds` passed first. Batches in flight are
        safe, the next call picks them up.
        """
        self._refuse_what_does_not_belong_here(run)
        self._refuse_if_the_whole_run_does_not_fit(run)
        shortest, longest = self.config.batch["poll_seconds"], self.config.batch["poll_seconds_max"]
        delay, waited, silent = shortest, 0.0, 0
        while True:
            try:
                self.reconcile()
                settled = self.collect()
                sent, blocked = self._send_what_fits(run, hold, last_block)
            except Unavailable as err:
                silent += 1
                if silent >= SILENT_POLLS:
                    raise NeedsAttention(f"no answer from the API {silent} times in a row ({err}). Nothing is lost, "
                                         "the same command goes on from here") from err
                self.say(f"  the API is not answering ({err}), waiting")
                settled = sent = 0
            else:
                silent = 0
                if not self.ledger.in_flight and not [g for g in self.plan(run, hold) if g.block <= last_block]:
                    problem = self._stopped or self.refused_too_often(run)
                    if problem:
                        raise NeedsAttention(problem)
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
        totals: dict[tuple[str, str], list] = {}
        for g in plan:
            total = totals.setdefault((g.arm, g.family), [0, 0.0, g.projection.basis])
            total[0] += g.projection.requests
            total[1] += g.projection.usd
        for (arm, family), (requests, usd, basis) in totals.items():
            append_line(self.store.plans_file, json.dumps(
                {"time": datetime.now(UTC).isoformat(timespec="seconds"), "gate": self.ledger.gate, "run": run,
                 "arm": arm, "family": family, "requests": requests, "usd": usd, "basis": basis}))

    def _refuse_what_does_not_belong_here(self, run: str) -> None:
        """A finished gate's answers are paid for. And a run that asks again needs to know what was cut off."""
        spec = self.config.runs[run]
        if spec.gate != self.ledger.gate:
            raise NeedsAttention(f"run {run} belongs to gate {spec.gate}, and this ledger pays for {self.ledger.gate}")
        if spec.closed:
            raise NeedsAttention(f"run {run} is closed since {spec.closed}. Its answers stay, and nothing more is sent")
        for name in spec.cut_off_in:
            other = self.progress(name)
            if other["left"] or other["in_flight"]:
                raise NeedsAttention(f"run {run} asks again what {name} left cut off, which has not ended")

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
        self._refuse_what_does_not_belong_here(run)
        self._close_interrupted_requests()
        if problem := self._stopped or self.refused_too_often(run):
            raise NeedsAttention(problem)  # a restart does not get around it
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
                if problem := self._stopped or self.refused_too_often(run):
                    raise NeedsAttention(problem)

    def _one(self, run: str, group: Group, spec: Spec, mode: str, call: Callable[[dict], Timed]) -> None:
        self._refuse_what_is_never_sent([spec])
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
