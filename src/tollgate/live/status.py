"""One screen that says whether a paid run could start, and where the money stands."""

from __future__ import annotations

import shutil

from tollgate.live.config import Config
from tollgate.live.docker import docker_version
from tollgate.live.keys import KEY_NAME, key_present
from tollgate.live.runner import Runner


def status_lines(config: Config, runner: Runner, *, key: bool | None = None, docker: str | None = "ask",
                 free_gb: float | None = None) -> list[str]:
    ledger = runner.ledger
    key = key_present() if key is None else key
    docker = docker_version() if docker == "ask" else docker
    free_gb = shutil.disk_usage(runner.store.root.parent).free / 1e9 if free_gb is None else free_gb
    coding = "on" if config.code_family["enabled"] else "off"
    lines = [
        f"key present      {'yes' if key else 'no'} ({KEY_NAME} in .env)",
        f"docker           {docker or 'not available'}",
        f"free disk        {free_gb:.1f} GB",
        f"coding tasks     {coding} (decided {config.code_family['checked']})",
        f"gate             {ledger.gate}",
        f"spent            ${ledger.actual_usd:.4f} of the ${ledger.cap:.2f} cap",
        f"in flight        {len(ledger.in_flight)} chunks, projected ${ledger.in_flight_usd:.4f}, "
        f"at most ${ledger.in_flight_worst_usd:.4f}",
    ]
    for chunk, state in ledger.in_flight.items():
        lines.append(f"                 {chunk}: {state.batch_id or 'no batch id yet, the next run looks for it'}")
    if ledger.torn_lines:
        lines.append(f"ledger           {ledger.torn_lines} incomplete lines were skipped")
    lines.append("")
    lines.append(f"{'run':8s}{'wanted':>8s}{'answered':>10s}{'in flight':>11s}{'gave up':>9s}{'left':>7s}")
    for run in config.runs:
        p = runner.progress(run)
        lines.append(f"{run:8s}{p['wanted']:8d}{p['answered']:10d}{p['in_flight']:11d}{p['gave_up']:9d}{p['left']:7d}")
    return lines


def plan_lines(config: Config, runner: Runner, run: str, hold: dict[str, int] | None = None) -> list[str]:
    """What a run would send now and what it should cost. Printed by every dry run."""
    groups = runner.plan(run, hold)
    ledger = runner.ledger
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
    lines += ["", f"requests         {count}", f"projected bill   ${usd:.4f}",
              f"with spent ${ledger.actual_usd:.4f} and in flight ${ledger.in_flight_usd:.4f}: ${total:.4f} "
              f"of the ${ledger.cap:.2f} cap, {verdict}"]
    return lines
