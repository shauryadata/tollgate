"""Command line for the live runs: `python -m tollgate.live <command>`.

Only `run` and `judge` can spend money, and only with `--execute`. Without it they print the request count
and the projected bill, and stop.
"""

from __future__ import annotations

import argparse
import sys

from tollgate.data.response_bank import SPLITS
from tollgate.live.config import MANIFEST_FILE, PROMPTS_FILE, load_config
from tollgate.live.keys import KeyProblem, load_key, refuse_shared_key


def _runner(config, api=None, gate=None):
    """The runner of one gate, on that gate's own ledger and cap. The default is the active gate."""
    from tollgate.live.bank import load_bank, load_manifest
    from tollgate.live.ledger import Ledger
    from tollgate.live.preflight import load_report, tokens_per_char
    from tollgate.live.prompts import build, committed
    from tollgate.live.runner import Runner, measured_elsewhere
    from tollgate.live.store import Store

    gate = gate or config.caps["gate"]
    tasks, store, manifest = load_bank("tasks"), Store(gate), load_manifest()
    prompts = committed(build(config, manifest, dict(zip(tasks["task_id"], tasks["prompt"], strict=True))))
    return Runner(config, api, Ledger(store.ledger_file, gate, config.cap(gate)), store, manifest, prompts,
                  tokens_per_char(load_report()), measured_before=measured_elsewhere(config, store),
                  say=lambda line: print(line, flush=True))


def _judge_runner(config, api=None, gate=None):
    """The ordinary runner, with finished answers in the place of tasks."""
    from tollgate.live.bank import load_bank
    from tollgate.live.export import graded_answers
    from tollgate.live.grade import load_evaluations
    from tollgate.live.judge import RUN, draw, judge_prompts, task_list

    runner = _runner(config, api, gate)
    answers = draw(config, graded_answers(config, runner.store))
    runner.manifest = task_list(answers)
    runner.prompts = {RUN: judge_prompts(answers, runner.store, load_evaluations(load_bank("tasks", "cal")))}
    return runner


def cmd_manifest(args) -> int:
    from tollgate.live.bank import build_manifest

    manifest = build_manifest(load_config())
    manifest.to_csv(MANIFEST_FILE, index=False)
    print(manifest.groupby(["split", "family"]).size().to_string())
    return 0


def cmd_prompts(args) -> int:
    from tollgate.live.bank import load_bank, load_manifest
    from tollgate.live.prompts import build, hashes

    tasks = load_bank("tasks")
    table = hashes(build(load_config(), load_manifest(), dict(zip(tasks["task_id"], tasks["prompt"], strict=True))))
    table.to_csv(PROMPTS_FILE, index=False, lineterminator="\n")
    print(table.groupby("prompt").size().to_string())
    return 0


def cmd_fetch_bank(args) -> int:
    from tollgate.live.bank import extract_responses, extract_tasks, load_manifest

    manifest = load_manifest()
    for kind in [args.kind] if args.kind else ["tasks", "responses"]:
        for split in [args.split] if args.split else SPLITS:
            extract = extract_tasks if kind == "tasks" else extract_responses
            print(f"wrote {extract(split, manifest)}", flush=True)
    return 0


def cmd_status(args) -> int:
    from tollgate.live.status import status_lines

    config = load_config()
    print("\n".join(status_lines(config, [_runner(config, gate=gate) for gate in config.gates])))
    return 0


def cmd_preflight(args) -> int:
    from tollgate.live.api import Api
    from tollgate.live.export import NotGraded
    from tollgate.live.judge import judge_config
    from tollgate.live.preflight import preflight, tokens_per_char

    config = load_config()
    runner = _runner(config)
    more = []
    if config.judge["gate"] == config.caps["gate"]:
        try:
            judge = _judge_runner(judge_config(config))
            more.append((judge.config, judge.manifest, judge.prompts))
        except NotGraded as err:
            print(f"the judge's prompts were not measured: {err}")
    report = preflight(config, Api(load_key(), config), runner.manifest, runner.prompts, more=more)
    for model, fact in report["models"].items():
        on = {k: [name for name, ok in fact[k].items() if ok] for k in ("thinking", "effort")}
        print(f"{model}: output up to {fact['max_tokens']}, thinking {on['thinking']}, effort {on['effort']}")
    for (arm, family), ratio in sorted(tokens_per_char(report).items()):
        print(f"{arm:12s}{family:15s}{1 / ratio:6.2f} characters per input token")
    print("\n".join(report["problems"]) or "no problems found")
    return 1 if report["problems"] else 0


def cmd_run(args) -> int:
    config = load_config()
    if args.name not in config.runs:
        print(f"no run named {args.name}. live.toml has: {', '.join(config.runs)}")
        return 2
    hold = {}
    if args.hold:
        arm, _, count = args.hold.partition("=")
        if arm not in config.runs[args.name].arms or not count.isdigit() or config.runs[args.name].mode != "batch":
            print(f"--hold {args.hold}: needs a batch run, one of its arms, and a number")
            return 2
        hold = {arm: int(count)}
    if args.blocks is not None and not 1 <= args.blocks <= len(config.blocks(args.name)):
        print(f"--blocks {args.blocks}: run {args.name} has {len(config.blocks(args.name))}")
        return 2
    return _plan_then_send(config, _runner, args.name, args, hold, args.blocks)


def cmd_judge(args) -> int:
    from tollgate.live.judge import RUN, judge_config

    return _plan_then_send(judge_config(load_config()), _judge_runner, RUN, args)


def _plan_then_send(config, make_runner, run, args, hold=None, blocks=None) -> int:
    """Print what the run would send and what it should cost. Send it only with --execute."""
    from tollgate.live import tables
    from tollgate.live.api import Api
    from tollgate.live.ledger import CapExceeded
    from tollgate.live.preflight import load_report, why_not_ready
    from tollgate.live.runner import NeedsAttention
    from tollgate.live.status import block_lines, plan_lines, rest_lines
    from tollgate.live.store import Busy, Store

    gate = config.runs[run].gate
    print("\n".join(plan_lines(config, make_runner(config, gate=gate), run, hold)), flush=True)
    if not args.execute:
        print("\ndry run, nothing was sent. Add --execute to spend.")
        return 0
    if gate in config.caps["finished"]:
        print(f"\nnot sent: gate {gate} is finished, and its answers are paid for")
        return 1
    problem = why_not_ready(config, load_report())
    if problem:
        print(f"\nnot sent: {problem}")
        return 1
    try:
        with Store(gate).lock():
            # Read the ledger again, now that nobody else can write.
            runner = make_runner(config, Api(load_key(), config), gate)
            print()
            finished = True
            if config.runs[run].mode == "batch":
                finished = runner.run_batches(run, args.max_minutes * 60, hold, blocks or float("inf"))
            else:
                runner.run_single(run)
            tables.build(config, runner.store)
    except (CapExceeded, NeedsAttention, Busy) as err:
        print(f"\nstopped: {err}")
        return 1
    if config.runs[run].mode == "batch":
        print("\n" + "\n".join([*block_lines(runner, run), "", *rest_lines(runner)]))
    state = "done" if finished else "still processing, run the same command to go on"
    print(f"\n{state}. Spent so far: ${runner.ledger.actual_usd:.4f} of ${runner.ledger.cap:.2f}")
    return 0


def cmd_rest(args) -> int:
    from tollgate.live.status import block_lines, rest_lines

    config = load_config()
    runner = _runner(config)
    for run, spec in config.runs.items():
        if spec.gate == config.caps["gate"] and spec.mode == "batch" and runner.ledger.started(run):
            print("\n".join([*block_lines(runner, run), ""]))
    print("\n".join(rest_lines(runner)))
    return 0


def cmd_tables(args) -> int:
    from tollgate.live import tables
    from tollgate.live.store import Store

    config = load_config()
    for name, table in tables.build(config, Store(config.caps["gate"])).items():
        print(f"{name}: {len(table)} rows")
    return 0


def cmd_grade(args) -> int:
    from tollgate.live.bank import load_bank
    from tollgate.live.grade import grade_all, load_evaluations
    from tollgate.live.store import Store

    config = load_config()
    grades = grade_all(config, Store(config.caps["gate"]), load_evaluations(load_bank("tasks")),
                       say=lambda line: print(line, flush=True))
    print(grades.groupby(["grader", "outcome"]).size().to_string())
    return 0


def cmd_export(args) -> int:
    from tollgate.live.bank import load_bank, load_manifest
    from tollgate.live.export import export
    from tollgate.live.grade import load_evaluations
    from tollgate.live.judge import export_verdicts, judge_config
    from tollgate.live.store import Store
    from tollgate.paths import ROOT

    config = load_config()
    evaluations, manifest = load_evaluations(load_bank("tasks", "cal")), load_manifest()
    written = [file for gate in config.gates for file in export(config, Store(gate), manifest)]
    written += export_verdicts(judge_config(config), Store(config.judge["gate"]), evaluations)
    for file in written:
        print(f"wrote {file.relative_to(ROOT)}")
    return 0


def cmd_build_grader(args) -> int:
    from tollgate.live.code_grader import IMAGE, build_image

    print(f"{IMAGE}: {int(build_image()) / 1e6:.0f} MB")
    return 0


def cmd_grade_bank_code(args) -> int:
    """Grade the bank's own coding answers, for results/live/grader_parity.json."""
    import time

    from tollgate.live.bank import load_bank, load_manifest
    from tollgate.live.code_grader import CODE_VERSION, Answer, grade_many
    from tollgate.live.config import LIVE_DATA

    folder = LIVE_DATA / "parity"
    manifest = load_manifest()
    order = manifest[manifest["family"] == "livecodebench"]["task_id"]
    texts = load_bank("responses").query("family == 'livecodebench'").groupby("task_id")
    jobs = [(task, [Answer(r.model_id, r.text or "") for r in texts.get_group(task).itertuples()]) for task in order]
    start = time.time()
    done = grade_many(jobs, folder / f"code_cells_{CODE_VERSION}.jsonl", workers=args.workers,
                      say=lambda line: print(line, flush=True))
    print(f"{len(done)} answers graded, {time.time() - start:.0f} s for this call")
    return 0


def cmd_schema(args) -> int:
    from tollgate.live.tables import schema_markdown
    from tollgate.paths import ROOT

    out = ROOT / "docs" / "live" / "SCHEMA.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(schema_markdown())
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tollgate.live", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, run, about):
        command = commands.add_parser(name, help=about)
        command.set_defaults(run=run)
        return command

    add("status", cmd_status, "key, Docker, disk, spend, and progress")
    add("preflight", cmd_preflight, "free checks against the live API")
    run = add("run", cmd_run, "send a run from live.toml (a dry run unless --execute is given)")
    run.add_argument("name")
    run.add_argument("--hold", metavar="ARM=N", help="batch runs: ARM answers only its first N tasks of each family")
    run.add_argument("--blocks", type=int, metavar="N", help="batch runs: stop after the first N blocks")
    judge = add("judge", cmd_judge, "ask a cheap arm to judge finished answers (a dry run unless --execute is given)")
    for paid in (run, judge):
        paid.add_argument("--execute", action="store_true", help="spend money")
        paid.add_argument("--max-minutes", type=float, default=float("inf"),
                          help="stop waiting for batches after this long")
    add("rest", cmd_rest, "what came back so far, and what the rest of the gate should cost")
    add("build-grader", cmd_build_grader, "build the grading container (needs Docker and the network)")
    bank_code = add("grade-bank-code", cmd_grade_bank_code, "grade the bank's coding answers in containers")
    bank_code.add_argument("--workers", type=int, default=2, help="containers at a time")
    add("grade", cmd_grade, "grade every finished answer that has no grade yet (coding answers need Docker)")
    add("export", cmd_export, "write the small tables in results/live that go into git")
    add("tables", cmd_tables, "rebuild the Parquet tables from the saved files")
    add("schema", cmd_schema, "rebuild docs/live/SCHEMA.md")
    add("manifest", cmd_manifest, "rebuild configs/live_manifest.csv")
    add("prompts", cmd_prompts, "rebuild configs/live_prompts.csv, the hashes of the prompts this project words itself")
    fetch = add("fetch-bank", cmd_fetch_bank, "stream the bank's files and keep the manifest tasks")
    fetch.add_argument("--kind", choices=("tasks", "responses"))
    fetch.add_argument("--split", choices=SPLITS)
    args = parser.parse_args(argv)
    try:
        refuse_shared_key()
        return args.run(args)
    except KeyProblem as err:
        print(f"refused: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
