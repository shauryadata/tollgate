"""Run dbt from the warehouse's own environment, against one DuckDB file.

dbt cannot be installed beside the pins of the analysis, so it has its own locked environment in warehouse/.venv, and
this module calls its program. Warnings are errors, so a deprecation cannot stay unseen.
Run it: `python -m tollgate.warehouse.dbt build`.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tollgate.warehouse import DATABASE, WAREHOUSE

DBT = WAREHOUSE / ".venv" / "bin" / "dbt"
PROJECT = "tollgate"


class DbtError(RuntimeError):
    pass


def environment(database: Path) -> dict[str, str]:
    """dbt reads the file's path from here. It sends nothing home."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    return env | {"TOLLGATE_WAREHOUSE": str(database), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false", "DO_NOT_TRACK": "1"}


def dbt(*args: str, database: Path = DATABASE, target: Path | None = None, quiet: bool = True) -> str:
    """One dbt command. Returns what it printed, and raises with that text if it failed."""
    if not DBT.exists():
        raise DbtError(f"{DBT} is missing. `make setup` installs the warehouse's environment.")
    target = target or WAREHOUSE / "target"
    command = [str(DBT), "--warn-error", *args, "--project-dir", str(WAREHOUSE), "--profiles-dir", str(WAREHOUSE),
               "--target-path", str(target), "--log-path", str(target.parent / "logs")]
    done = subprocess.run(command, env=environment(database), capture_output=True, text=True)
    if not quiet:
        print(done.stdout, end="")
    if done.returncode:
        raise DbtError(f"dbt {' '.join(args)} failed:\n{done.stdout[-6000:]}\n{done.stderr[-2000:]}")
    return done.stdout


def compiled(target: Path | None = None) -> Path:
    """Where `dbt compile` writes the SQL of the analyses, with every ref resolved."""
    return (target or WAREHOUSE / "target") / "compiled" / PROJECT / "analyses"


if __name__ == "__main__":
    try:
        dbt(*sys.argv[1:], quiet=False)
    except DbtError as failure:
        sys.exit(str(failure))
