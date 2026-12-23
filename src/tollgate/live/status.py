"""One screen that says whether a paid run could start, and where the money stands."""

from __future__ import annotations

import shutil
from dataclasses import replace

from tollgate.live.config import Config
from tollgate.live.docker import docker_version
from tollgate.live.keys import KEY_NAME, key_present
from tollgate.live.runner import Group, Runner
from tollgate.live.stop_rule import rest_of_gate
from tollgate.live.store import MIN_FREE_BYTES


def status_lines(config: Config, runners: list[Runner], *, key: bool | None = None, docker: str | None = "ask",
                 free_gb: float | None = None) -> list[str]:
    """The machine once, then each gate with its own spend, cap, and runs."""
    key = key_present() if key is None else key
    docker = docker_version() if docker == "ask" else docker
    free_gb = shutil.disk_usage(runners[0].store.root.parent).free / 1e9 if free_gb is None else free_gb
    coding = "on" if config.code_family["enabled"] else "off"
    lines = [
        f"key present      {'yes' if key else 'no'} ({KEY_NAME} in .env)",
        f"docker           {docker or 'not available'}",
        f"free disk        {free_gb:.1f} GB",
        f"coding tasks     {coding} (decided {config.code_family['checked']})",
    ]
    return lines + [line for runner in runners for line in ("", *gate_lines(config, runner))]


def gate_lines(config: Config, runner: Runner) -> list[str]:
    ledger = runner.ledger
    lines = [
        f"gate             {ledger.gate}{'' if ledger.gate == config.caps['gate'] else ', finished'}",
        f"spent            ${ledger.actual_usd:.4f} of the ${ledger.cap:.2f} cap",
        f"in flight        {len(ledger.in_flight)} chunks, projected ${ledger.in_flight_usd:.4f}, "
        f"at most ${ledger.in_flight_worst_usd:.4f}",
    ]
    for chunk, state in ledger.in_flight.items():
        lines.append(f"                 {chunk}: {state.batch_id or 'no batch id yet, the next run looks for it'}")
    if ledger.torn_lines:
        lines.append(f"ledger           {ledger.torn_lines} incomplete lines were skipped")
    lines.append(f"{'run':8s}{'wanted':>8s}{'answered':>10s}{'in flight':>11s}{'gave up':>9s}{'left':>7s}")
    for run in (r.id for r in config.runs.values() if r.gate == ledger.gate):
        p, closed = runner.progress(run), "  closed" if config.runs[run].closed else ""
        lines.append(f"{run:8s}{p['wanted']:8d}{p['answered']:10d}{p['in_flight']:11d}{p['gave_up']:9d}{p['left']:7d}"
                     f"{closed}")
    return lines


def plan_lines(config: Config, runner: Runner, run: str, hold: dict[str, int] | None = None) -> list[str]:
    """What a run would send now and what it should cost. Printed by every dry run."""
    planned = runner.plan(run, hold)
    groups, ledger = merged(planned), runner.ledger
    held = [f"{arm} answers only its first {n} tasks of each family for now" for arm, n in (hold or {}).items()]
    lines = [f"run {run}: {config.runs[run].purpose}", *held, "",
             f"{'arm':12s}{'family':15s}{'requests':>9s}{'in tok':>8s}{'out tok':>9s}{'projected $':>13s}"
             f"{'at most $':>11s}  output tokens from"]
    for g in groups:
        p = g.projection
        lines.append(f"{g.arm:12s}{g.family:15s}{p.requests:9d}{p.input_tokens:8.0f}{p.output_tokens:9.0f}"
                     f"{p.usd:13.4f}{p.worst_usd:11.2f}  {p.basis}")
    usd, count = sum(g.projection.usd for g in groups), sum(g.projection.requests for g in groups)
    total = ledger.actual_usd + ledger.in_flight_usd + usd
    verdict = "fits"
    if total > ledger.cap:
        verdict = "it would stop at the cap" if config.runs[run].stops_at_cap else "DOES NOT FIT"
    blocks = sorted({g.block for g in planned})
    if len(blocks) > 1:
        lines.append("")
        for b in blocks:
            mine = [g.projection for g in planned if g.block == b]
            lines.append(f"block {b}          {sum(p.requests for p in mine)} requests, projected "
                         f"${sum(p.usd for p in mine):.4f}, at most ${sum(p.worst_usd for p in mine):.2f}")
    worst = sum(g.projection.worst_usd for g in groups)
    lines += ["", f"requests         {count}", f"projected bill   ${usd:.4f}", f"worst case       ${worst:.2f}",
              f"free disk        {runner.store.free_bytes() / 1e9:.1f} GB, and nothing is sent below "
              f"{MIN_FREE_BYTES / 1e9:.0f} GB",
              f"with spent ${ledger.actual_usd:.4f} and in flight ${ledger.in_flight_usd:.4f}: ${total:.4f} "
              f"of the ${ledger.cap:.2f} cap, {verdict}"]
    return lines


def merged(groups: list[Group]) -> list[Group]:
    """One group per arm and family, whatever the blocks. Each block is priced from the same measured means."""
    out: dict[tuple[str, str], Group] = {}
    for g in groups:
        key, p = (g.arm, g.family), g.projection
        if key in out:
            q = out[key].projection
            n = p.requests + q.requests
            p = replace(p, requests=n, usd=p.usd + q.usd, worst_usd=p.worst_usd + q.worst_usd,
                        input_tokens=(p.input_tokens * p.requests + q.input_tokens * q.requests) / n)
        out[key] = replace(g, projection=p, block=1)
    return sorted(out.values(), key=lambda g: g.projection.usd / g.projection.requests)


def block_lines(runner: Runner, run: str) -> list[str]:
    """What came back, block by block: the counts to look at before the next block goes out."""
    lines = [f"{'run':7s}{'block':>6s}  {'arm':12s}{'answers':>9s}{'refused':>9s}{'cut off':>9s}"
             f"{'failed requests':>17s}{'gave up':>9s}"]
    return lines + [f"{c['run']:7s}{c['block']:6d}  {c['arm']:12s}{c['answers']:9d}{c['refused']:9d}{c['cut_off']:9d}"
                    f"{c['failed_requests']:17d}{c['gave_up']:9d}" for c in runner.block_counts(run)]


def rest_lines(runner: Runner) -> list[str]:
    """Spent, in flight, and what the gate should still cost: at the measured means, and with the safety factor."""
    ledger, factor = runner.ledger, runner.config.caps["measured_multiplier"]
    plain, safe = rest_of_gate(runner), rest_of_gate(runner, multiplier=factor)
    already = ledger.actual_usd + ledger.in_flight_usd
    each = ", ".join(f"{run} ${usd:.2f}" for run, usd in plain.items())
    return [f"spent            ${ledger.actual_usd:.4f}", f"in flight        ${ledger.in_flight_usd:.4f} projected",
            f"rest of the gate ${sum(plain.values()):.2f} at the measured means ({each})",
            f"gate total       ${already + sum(plain.values()):.2f} at the measured means, "
            f"${already + sum(safe.values()):.2f} with the factor of {factor}, of the ${ledger.cap:.2f} cap"]
