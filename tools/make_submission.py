"""Build EE608_FinalProject_ssingh88_code.zip for the course. Run with `make submission`.

The archive holds the tracked files under INCLUDE, as they are in the working tree, inside one top
folder. Only git-tracked files go in, so no dataset file (data/ is git-ignored), no .git and no caches.
RouterBench has no license, so its data must never be in the archive. The script checks that too.
"""

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "EE608_FinalProject_ssingh88_code"
INCLUDE = ("README_SUBMISSION.md", "Makefile", "pyproject.toml", "uv.lock", "requirements.txt", ".python-version",
           "src/", "experiments/", "tests/", "results/", "figures/", "tools/", "docs/DATA.md", "docs/ee608/")
FORBIDDEN_SUFFIXES = (".pkl", ".parquet", ".jsonl")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def main() -> None:
    tracked = git("ls-files", "-z").split("\0")
    files = sorted(f for f in tracked if f and any(f == p or (p.endswith("/") and f.startswith(p)) for p in INCLUDE))
    missing = [p for p in INCLUDE if not any(f == p or f.startswith(p) for f in files)]
    if missing:
        sys.exit(f"Nothing tracked for {', '.join(missing)}. Commit those files first.")
    bad = [f for f in files if f.startswith("data/") or f.endswith(FORBIDDEN_SUFFIXES)]
    if bad:
        sys.exit(f"Refusing to package dataset files: {', '.join(bad)}")
    changed = git("status", "--porcelain", "--", *INCLUDE).strip()
    if changed:
        print("Note: these files have uncommitted changes. The archive takes them as they are now:\n" + changed)

    out = ROOT / f"{NAME}.zip"
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in files:
            zf.write(ROOT / f, f"{NAME}/{f}")
        zf.comment = f"tollgate commit {git('rev-parse', '--short', 'HEAD').strip()}".encode()
    size = out.stat().st_size
    print(f"wrote {out.name}: {len(files)} files, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
