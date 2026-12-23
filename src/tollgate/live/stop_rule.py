"""What the rest of a gate should cost, and the rule that makes it smaller if the cap is too low.

The rule was fixed before the first evaluation request. It looks at cost alone and never at quality:

  After block 1 of the main run is charged, project the rest of the gate from the measured means. If spent plus
  that projection is over the cap, lower the MMLU-Pro target to the largest multiple of 250 that fits. All coding
  tasks stay.
"""

from __future__ import annotations

from collections import Counter

from tollgate.live.runner import Runner

STEP = 250
MAIN = "b1"


def rest_of_gate(runner: Runner, target: int | None = None, multiplier: float = 1.0) -> dict[str, float]:
    """The projected bill of everything the gate's batch runs still have to send.

    `target` counts only the first so many MMLU-Pro tasks of the main run. The default multiplier takes the measured
    means as they are, without the safety factor that the harness uses before it sends a chunk.
    """
    config, out = runner.config, {}
    for run, spec in config.runs.items():
        if spec.gate != runner.ledger.gate or spec.mode != "batch":
            continue
        if spec.cut_off_in:
            out[run] = _asked_again(runner, run, target, multiplier)
            continue
        dropped = _beyond(runner, run, target)
        projector = runner.projector(run, multiplier)
        out[run] = sum(projector.project(g.arm, g.family, [len(runner.prompts[s.task_id]) for s in g.specs
                                                           if s.custom_id not in dropped], batch=True).usd
                       for g in runner.plan(run))
    return out


def _beyond(runner: Runner, run: str, target: int | None) -> set[str]:
    """The requests of the main run for MMLU-Pro tasks after the target."""
    if run != MAIN or target is None:
        return set()
    seen, out = Counter(), set()
    for s in runner.specs(run):
        if s.family == "mmlu_pro":
            seen[s.arm] += 1
            if seen[s.arm] > target:
                out.add(s.custom_id)
    return out


def _asked_again(runner: Runner, run: str, target: int | None, multiplier: float) -> float:
    """The main run has not ended, so this scales up how often each arm was cut off so far."""
    again = runner.config.runs[run]
    dropped = _beyond(runner, again.cut_off_in, target)
    specs = {s.custom_id: s for s in runner.specs(again.cut_off_in) if s.custom_id not in dropped}
    done, _, _, _ = runner._outcomes()
    answered = Counter((s.arm, s.family) for c, s in specs.items() if c in done)
    wanted = Counter((s.arm, s.family) for s in specs.values())
    chars = Counter()
    for s in specs.values():
        chars[s.arm, s.family] += len(runner.prompts[s.task_id])
    cut = Counter((s.arm, s.family) for s in runner.specs(run))
    asked = Counter((s.arm, s.family) for s in runner.specs(run) if s.custom_id in done)
    projector, total = runner.projector(run, multiplier), 0.0
    for key, n in cut.items():
        expected = max(n * wanted[key] / max(answered[key], 1) - asked[key], 0.0)
        one = projector.project(*key, [chars[key] / wanted[key]], batch=True)
        total += expected * one.usd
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
