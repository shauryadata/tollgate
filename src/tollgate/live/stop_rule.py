"""What the rest of a gate should cost, and the rule that makes it smaller if the cap is too low.

The rule was fixed before the first evaluation request. It looks at cost alone and never at quality:

  Project the rest of the gate from the measured means. If spent plus that projection is over the cap, lower the
  MMLU-Pro target of the main run to the largest multiple of 250 that fits. All coding tasks stay.

It is applied when the calibration has given the new prompt a price, again when the size of the main run changed, and
once more after block 1 of the main run.
"""

from __future__ import annotations

from collections import Counter

from tollgate.live.runner import Runner

STEP = 250
MAIN = "c1"


def rest_of_gate(runner: Runner, target: int | None = None, multiplier: float = 1.0) -> dict[str, float]:
    """The projected bill of everything the gate's open batch runs still have to send.

    `target` counts only the first so many MMLU-Pro tasks of the main run. The default multiplier takes the measured
    means as they are, without the safety factor that the harness uses before it sends a chunk.
    """
    out = {}
    for run in runner.config.open_runs:
        if run.mode != "batch":
            continue
        if run.cut_off_in:
            out[run.id] = _asked_again(runner, run.id, target, multiplier)
            continue
        dropped = _beyond(runner, target) if run.id == MAIN else set()
        projector = runner.projector(run.id, multiplier)
        out[run.id] = sum(projector.project(g.arm, g.family, [len(runner.text(s)) for s in g.specs
                                                              if s.custom_id not in dropped], batch=True).usd
                          for g in runner.plan(run.id))
    return out


def _beyond(runner: Runner, target: int | None) -> set[str]:
    """The requests of the main run for MMLU-Pro tasks after the target."""
    if target is None:
        return set()
    seen, out = Counter(), set()
    for s in runner.specs(MAIN):
        if s.family == "mmlu_pro":
            seen[s.arm] += 1
            if seen[s.arm] > target:
                out.add(s.custom_id)
    return out


def _asked_again(runner: Runner, run: str, target: int | None, multiplier: float) -> float:
    """What it should cost to ask again for every answer that is cut off.

    For the answers that are in, their number is known. For the others it follows from how often the arm was cut off
    so far, in every answer of this gate to the same wording.
    """
    config, again, dropped = runner.config, runner.config.runs[run], _beyond(runner, target)
    done, out, _, _ = runner._outcomes()
    seen, cut = Counter(), Counter()
    for name, other in config.runs.items():
        if other.gate != runner.ledger.gate or other.max_tokens is not None:
            continue
        asked = {s.custom_id: s for s in runner.specs(name)}
        for r in runner._ended(name):
            s = asked.get(r.custom_id)
            if s and r.kind == "succeeded" and s.prompt == config.prompt_of(run, s.family):
                seen[s.arm, s.family] += 1
                cut[s.arm, s.family] += r.stop_reason == "max_tokens"
    tasks, unanswered, chars = Counter(), Counter(), Counter()
    for s in (s for name in again.cut_off_in for s in runner.specs(name)):
        if s.custom_id in dropped or s.arm not in again.arms or s.prompt != config.prompt_of(run, s.family):
            continue
        tasks[s.arm, s.family] += 1
        unanswered[s.arm, s.family] += s.custom_id not in done
        chars[s.arm, s.family] += len(runner.text(s))
    waiting = Counter((s.arm, s.family) for s in runner.specs(run) if s.custom_id not in done | out)
    projector, total = runner.projector(run, multiplier), 0.0
    for key, n in tasks.items():
        expected = waiting[key] + unanswered[key] * cut[key] / max(seen[key], 1)
        total += expected * projector.project(*key, [chars[key] / n], batch=True).usd
    return total


def stop_rule(runner: Runner) -> dict:
    """The rule's answer: how many MMLU-Pro tasks the main run may keep."""
    full, cap = runner.config.runs[MAIN].tasks["mmlu_pro"], runner.ledger.cap
    already = runner.ledger.actual_usd + runner.ledger.in_flight_usd

    def total(target: int) -> float:
        return already + sum(rest_of_gate(runner, target).values())

    targets = [full, *(n for n in range(full // STEP * STEP, 0, -STEP) if n < full)]
    fits = next((n for n in targets if total(n) <= cap), None)
    if fits is None:
        raise ValueError(f"no multiple of {STEP} tasks fits the ${cap:.2f} cap")
    rest = rest_of_gate(runner)
    return {"spent_usd": runner.ledger.actual_usd, "in_flight_usd": runner.ledger.in_flight_usd, "rest_usd": rest,
            "total_usd": already + sum(rest.values()), "cap_usd": cap, "mmlu_pro_planned": full,
            "mmlu_pro_kept": fits, "total_at_the_kept_size_usd": total(fits),
            "total_with_the_safety_factor_usd": already + sum(rest_of_gate(
                runner, multiplier=runner.config.caps["measured_multiplier"]).values())}
