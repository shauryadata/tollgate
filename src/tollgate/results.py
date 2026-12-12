"""Write and read results files. Every file carries the seeds, versions, and commit that produced it."""

from __future__ import annotations

import json
import math
import platform
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from tollgate.paths import RESULTS, ROOT


def environment() -> dict:
    from importlib.metadata import version

    import cvxpy
    import highspy  # noqa: F401
    import pandas
    import scipy
    import sklearn

    return {
        "python": platform.python_version(), "numpy": np.__version__, "pandas": pandas.__version__,
        "scipy": scipy.__version__, "scikit-learn": sklearn.__version__, "cvxpy": cvxpy.__version__,
        "clarabel": version("clarabel"), "highspy": version("highspy"), "machine": platform.machine(),
    }


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src"], cwd=ROOT, capture_output=True,
                               text=True).stdout.strip()
        return out.stdout.strip() + ("+uncommitted-src" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def clean(obj):
    """JSON-safe copy: numpy types become Python types, NaN and infinity become None."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return clean(obj.tolist())
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        x = float(obj)
        return x if math.isfinite(x) else None
    return obj


class Run:
    """Context for one experiment: `run = Run(__file__, seeds={...})`, then `run.write(name, payload)`."""

    def __init__(self, script: str, seeds: dict | None = None):
        self.script = Path(script).name
        self.seeds = seeds or {}
        self.t0 = time.time()

    def write(self, name: str, payload: dict) -> Path:
        meta = {
            "script": f"experiments/{self.script}", "written_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "seconds": round(time.time() - self.t0, 2), "git_commit": git_commit(), "seeds": self.seeds,
            "environment": environment(),
        }
        RESULTS.mkdir(parents=True, exist_ok=True)
        out = RESULTS / f"{name}.json"
        out.write_text(json.dumps(clean({"meta": meta, **payload}), indent=1) + "\n")
        print(f"wrote {out.relative_to(ROOT)}")
        return out


def read(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text())


def lookup(name: str, key: str):
    """Fetch a value by a dotted key, for example lookup('reproduction', 'rows.0.obtained')."""
    node = read(name)
    for part in key.split("."):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node
