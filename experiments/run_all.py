"""Run every numbered experiment in order: processed data in, results, figures and NUMBERS.md out.

This is `make ee608`. Each script runs in its own isolated Python process, one at a time, so the
timing experiment (08) has the machine to itself. The run stops at the first script that fails.
Writes results/run_all.json with the time each script took.
"""

import subprocess
import sys
import time

from tollgate.data import response_bank, routerbench
from tollgate.paths import ROOT
from tollgate.results import Run

NEEDED = [routerbench.PARQUET] + [response_bank.processed_path(kind, split)
                                  for kind in ("scores", "responses", "tasks") for split in response_bank.SPLITS]


def main() -> None:
    missing = [p.relative_to(ROOT) for p in NEEDED if not p.exists()]
    if missing:
        sys.exit("Processed data is missing (" + ", ".join(map(str, missing)) + "). Run `make data` first.")
    run = Run(__file__)
    scripts = sorted((ROOT / "experiments").glob("[0-9][0-9]_*.py"))
    timings = []
    for script in scripts:
        print(f"\n=== {script.name}", flush=True)
        t0 = time.time()
        done = subprocess.run([sys.executable, "-I", str(script)], cwd=ROOT)
        seconds = round(time.time() - t0, 1)
        if done.returncode != 0:
            sys.exit(f"{script.name} failed after {seconds} s (exit code {done.returncode}). Stopping.")
        timings.append({"script": f"experiments/{script.name}", "seconds": seconds})
        print(f"=== {script.name} finished in {seconds} s", flush=True)
    total = round(sum(t["seconds"] for t in timings), 1)
    run.write("run_all", {
        "description": "Wall-clock time of each experiment script in one `make ee608` run, in seconds. Scripts ran "
                       "one at a time, each in its own process. total_seconds is their sum.",
        "scripts": timings, "total_seconds": total,
    })
    print(f"\nAll {len(timings)} scripts finished in {total / 60:.1f} minutes.")


if __name__ == "__main__":
    main()
