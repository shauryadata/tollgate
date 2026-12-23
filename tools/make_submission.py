"""Build EE608_FinalProject_ssingh88_code.zip for the course. Run with `make submission`.

The archive holds the files under INCLUDE as they are in the tag of the submitted commit, inside one top folder.
They are read from git and not from the working tree, so later gates can never change or add anything. Only
tracked files go in, so no dataset file, no .git and no caches. RouterBench has no license, so its data must
never be in the archive. The script checks that too.
"""

import io
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = "ee608-submission"
NAME = "EE608_FinalProject_ssingh88_code"
INCLUDE = ("README_SUBMISSION.md", "Makefile", "pyproject.toml", "uv.lock", "requirements.txt", ".python-version",
           "src/", "experiments/", "tests/", "results/", "figures/", "tools/", "docs/DATA.md", "docs/ee608/")
FORBIDDEN_SUFFIXES = (".pkl", ".parquet", ".jsonl")


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def build(out: Path) -> int:
    """Write the archive and return how many files it holds."""
    if subprocess.run(["git", "rev-parse", "-q", "--verify", TAG], cwd=ROOT, capture_output=True).returncode:
        sys.exit(f"The tag {TAG} is not in this clone. Fetch it with `git fetch --tags`.")
    with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", TAG))) as tree:
        members = {m.name: m for m in tree.getmembers() if m.isfile()}
        files = sorted(f for f in members if any(f == p or (p.endswith("/") and f.startswith(p)) for p in INCLUDE))
        missing = [p for p in INCLUDE if not any(f == p or f.startswith(p) for f in files)]
        bad = [f for f in files if f.startswith("data/") or f.endswith(FORBIDDEN_SUFFIXES)]
        if missing:
            sys.exit(f"Nothing in the tag for {', '.join(missing)}.")
        if bad:
            sys.exit(f"Refusing to package dataset files: {', '.join(bad)}")
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for f in files:
                info = zipfile.ZipInfo(f"{NAME}/{f}", time.gmtime(members[f].mtime)[:6])
                info.external_attr = (0o100000 | members[f].mode) << 16
                zf.writestr(info, tree.extractfile(f).read(), zipfile.ZIP_DEFLATED, 9)
            zf.comment = f"tollgate commit {git('rev-parse', '--short', TAG + '^{commit}').decode().strip()}".encode()
    return len(files)


def main() -> None:
    out = ROOT / f"{NAME}.zip"
    count = build(out)
    print(f"wrote {out.name} from the tag {TAG}: {count} files, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
