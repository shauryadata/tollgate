"""Download, verify, and convert both datasets to Parquet. Run with `make data`.

Usage: python -I -m tollgate.data.prepare [--only routerbench|bank]
"""

from __future__ import annotations

import argparse
import time

from tollgate.data import response_bank


def prepare_bank() -> None:
    for split in response_bank.SPLITS:
        print(f"[bank] scores {split}", flush=True)
        response_bank.build_scores(split)
    for kind in ("responses", "tasks"):
        for split in response_bank.SPLITS:
            out = response_bank.processed_path(kind, split)
            if out.exists():
                print(f"[bank] {kind} {split}: already built ({out.name})", flush=True)
                continue
            t0 = time.time()
            print(f"[bank] streaming {kind} {split}", flush=True)
            response_bank.build_streamed(kind, split)
            print(f"[bank] {kind} {split} done in {time.time() - t0:.0f} s", flush=True)


def prepare_routerbench() -> None:
    from tollgate.data import routerbench

    print("[routerbench] fetch, verify, safe load, write Parquet", flush=True)
    out = routerbench.build()
    print(f"[routerbench] wrote {out}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["routerbench", "bank"])
    args = ap.parse_args()
    if args.only in (None, "routerbench"):
        prepare_routerbench()
    if args.only in (None, "bank"):
        prepare_bank()


if __name__ == "__main__":
    main()
