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
        "system": platform.system(), "cpu": cpu_name(),
    }


def cpu_name() -> str | None:
    """The processor's name. Timings depend on it, so NUMBERS.md names it next to them."""
    try:
        if platform.system() == "Darwin":
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True)
            return out.stdout.strip() or None
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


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
        file, home = Path(script).resolve(), ROOT / "experiments"
        self.script = file.relative_to(home).as_posix() if file.is_relative_to(home) else file.name
        self.seeds = seeds or {}
        self.t0 = time.time()

    def write(self, name: str, payload: dict) -> Path:
        meta = {
            "script": f"experiments/{self.script}", "written_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "seconds": round(time.time() - self.t0, 2), "git_commit": git_commit(), "seeds": self.seeds,
            "environment": environment(),
        }
        out = RESULTS / f"{name}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(clean({"meta": meta, **payload}), indent=1) + "\n")
        print(f"wrote {out.relative_to(ROOT)}")
        return out


def read(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text())


def lookup(name: str, key: str):
    """Fetch a value from results/<name>.json by a key path such as summary/clarabel/max_abs_objective_minus_highs.

    Parts are separated by '/'. A part is a dict key, a list index, '*' (every child, giving a list), or a
    selector such as rows[kind=task-mean,budget_fraction=0.05] that picks the one list entry whose fields
    match. In a dict key, '~1' stands for '/'.
    """
    return resolve(read(name), key)


def _parts(key: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in key:
        depth += (ch == "[") - (ch == "]")
        if ch == "/" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return parts + [cur]


def _matches(value, want: str) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return math.isclose(value, float(want), rel_tol=1e-9, abs_tol=1e-12)
        except ValueError:
            return False
    return str(value) == want


def resolve(node, key: str):
    parts = _parts(key)
    for i, part in enumerate(parts):
        if part == "*":
            rest = "/".join(parts[i + 1:])
            return [resolve(child, rest) for child in (node.values() if isinstance(node, dict) else node)]
        name, _, selector = part.partition("[")
        if name:
            node = node[int(name)] if isinstance(node, list) else node[name.replace("~1", "/").replace("~0", "~")]
        if selector:
            conditions = [c.split("=", 1) for c in selector.removesuffix("]").split(",")]
            hits = [e for e in node if all(_matches(e.get(f), v) for f, v in conditions)]
            if len(hits) != 1:
                raise KeyError(f"{part!r} matched {len(hits)} entries, expected 1")
            node = hits[0]
    return node
