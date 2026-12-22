"""Command line for the live runs: `python -m tollgate.live <command>`.

Commands that can spend money are dry runs unless `--execute` is given.
"""

from __future__ import annotations

import argparse
import sys

from tollgate.data.response_bank import SPLITS
from tollgate.live.config import MANIFEST_FILE, load_config


def cmd_manifest(args) -> int:
    from tollgate.live.bank import build_manifest

    manifest = build_manifest(load_config())
    manifest.to_csv(MANIFEST_FILE, index=False)
    print(manifest.groupby(["split", "family"]).size().to_string())
    return 0


def cmd_fetch_bank(args) -> int:
    from tollgate.live.bank import extract_responses, extract_tasks, load_manifest

    manifest = load_manifest()
    for kind in [args.kind] if args.kind else ["tasks", "responses"]:
        for split in [args.split] if args.split else SPLITS:
            extract = extract_tasks if kind == "tasks" else extract_responses
            print(f"wrote {extract(split, manifest)}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tollgate.live", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("manifest", help="rebuild configs/live_manifest.csv").set_defaults(run=cmd_manifest)
    fetch = commands.add_parser("fetch-bank", help="stream the bank's files and keep the manifest tasks")
    fetch.add_argument("--kind", choices=("tasks", "responses"))
    fetch.add_argument("--split", choices=SPLITS)
    fetch.set_defaults(run=cmd_fetch_bank)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
