"""Land the committed tables in schema `raw`, as they are.

Every column stays text and an empty cell stays an empty text, so nothing is decided here. Typing, renaming, and
cleaning happen in dbt. Each row also says which file it came from, the file's hash, its row number, and when it was
loaded. Loading a file again changes nothing. Run it: `python -m tollgate.warehouse.land [--until 2B]`.
"""

from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd

from tollgate.live.config import load_config
from tollgate.paths import ROOT
from tollgate.warehouse import DATABASE

SCHEMA = "raw"
ALWAYS = "always"  # the lists of tasks belong to no gate
BY_RUN = "run"  # the file holds more than one gate, and a row has the gate of its run
ADDED = ("_file", "_file_sha256", "_row", "_loaded_at")


@dataclass(frozen=True)
class Source:
    """One committed file and the raw table that holds it."""

    table: str
    file: str  # the path in the repo
    gate: str  # the gate that wrote it, BY_RUN, or ALWAYS
    key: tuple[str, ...]  # what one row is
    row: str  # the same in words, for the docs


ANSWER = ("task_id", "arm", "run", "sample_index")
SOURCES = (
    Source("pilot_scores", "results/live/pilot_scores.csv", "2A", ANSWER, "One graded answer of Gate 2A"),
    Source("eval_scores", "results/live/eval_scores.csv", BY_RUN, ANSWER, "One graded answer of Gate 2B or 2C"),
    Source("eval_token_limit", "results/live/eval_token_limit.csv", "2B", ANSWER,
           "One cut-off answer asked again with more room"),
    Source("pilot_spend", "results/live/pilot_spend.csv", "2A", ("chunk_id",), "One chunk of requests of Gate 2A"),
    Source("eval_spend", "results/live/eval_spend.csv", "2B", ("chunk_id",), "One chunk of requests of Gate 2B"),
    Source("effort_spend", "results/live/effort_spend.csv", "2C", ("chunk_id",), "One chunk of requests of Gate 2C"),
    Source("pilot_plans", "results/live/pilot_plans.csv", "2A", ("run", "arm", "family"),
           "The projection before a run of Gate 2A, for one arm and family"),
    Source("eval_plans", "results/live/eval_plans.csv", "2B", ("run", "arm", "family"),
           "The projection before a run of Gate 2B, for one arm and family"),
    Source("effort_plans", "results/live/effort_plans.csv", "2C", ("run", "arm", "family"),
           "The projection before a run of Gate 2C, for one arm and family"),
    Source("bank_scores", "results/live/bank_scores.csv", "2B", ("task_id", "model_id"),
           "One stored answer of a model of the bank to a task in use, graded by us and by the bank"),
    Source("pilot_bank", "results/live/pilot_bank.csv", "2A", ("task_id", "model_id"),
           "One stored answer of a model of the bank to a calibration task, as Gate 2A exported it"),
    Source("public_tests", "results/live/public_tests.csv", "2C", ANSWER,
           "The code of one probe answer, run on the task's public tests"),
    Source("judge_verdicts", "results/live/judge_verdicts.csv", "2A", ("answer",), "One answer read by the judge"),
    Source("live_manifest", "configs/live_manifest.csv", ALWAYS, ("task_id",), "One task in use"),
    Source("live_flags", "configs/live_flags.csv", ALWAYS, ("task_id", "flag"), "One flag on one task"),
    Source("live_prompts", "configs/live_prompts.csv", ALWAYS, ("task_id", "prompt"),
           "The fingerprint of the answer-only prompt of one task"),
    Source("category_plan", "results/warehouse/category_plan.csv", "2C", ("menu", "budget_share", "category", "arm"),
           "The share of one category that the category plan sends to one arm, at one budget, on one menu"),
)


def sha256(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def read_as_text(file: Path) -> pd.DataFrame:
    """The file with every cell as the text that is in it. An empty cell is an empty text, not a missing value."""
    frame = pd.read_csv(file, dtype=str, keep_default_na=False)
    frame.insert(len(frame.columns), "_row", range(1, len(frame) + 1))
    return frame


def rows_until(frame: pd.DataFrame, source: Source, until: str | None) -> pd.DataFrame:
    """The rows whose gate is not later than `until`."""
    config = load_config()
    if until is None or source.gate == ALWAYS:
        return frame
    if until not in config.gates:
        raise ValueError(f"unknown gate {until}: {config.gates}")
    place = {gate: i for i, gate in enumerate(config.gates)}
    if source.gate == BY_RUN:
        gate = frame["run"].map({r.id: r.gate for r in config.runs.values()})
        if gate.isna().any():
            raise ValueError(f"{source.file}: a run that the config does not have")
        return frame[gate.map(place) <= place[until]]
    return frame if place[source.gate] <= place[until] else frame.iloc[:0]


def land_file(con: duckdb.DuckDBPyConnection, source: Source, until: str | None, now: datetime,
              root: Path = ROOT) -> int:
    """Put the new rows of one file into its raw table. Returns how many were added."""
    file = root / source.file
    digest, frame = sha256(file), read_as_text(file)
    columns = [c for c in frame.columns if c != "_row"]
    name = f"{SCHEMA}.{source.table}"
    there = [r[0] for r in con.execute(
        "select column_name from information_schema.columns where table_schema = ? and table_name = ? "
        "order by ordinal_position", [SCHEMA, source.table]).fetchall()]
    if there and there != [*columns, *ADDED]:
        con.execute(f"drop table {name}")  # the file has other columns than before, so nothing of the old table fits
        there = []
    if not there:
        typed = ", ".join(f'"{c}" varchar' for c in columns)
        con.execute(f"create table {name} ({typed}, _file varchar, _file_sha256 varchar, _row bigint, "
                    "_loaded_at timestamp)")
    # A file that has changed is taken out whole. Its rows come back below with the new hash and the new time.
    con.execute(f"delete from {name} where _file_sha256 <> ?", [digest])
    landing = rows_until(frame, source, until)  # noqa: F841, DuckDB reads the frame by its name
    select = ", ".join(f'"{c}"' for c in columns)
    before = con.execute(f"select count(*) from {name}").fetchone()[0]
    con.execute(f"insert into {name} select {select}, ?, ?, _row, ? from landing "
                f"where _row not in (select _row from {name})", [source.file, digest, now])
    return con.execute(f"select count(*) from {name}").fetchone()[0] - before


def land(database: Path = DATABASE, until: str | None = None, now: datetime | None = None,
         root: Path = ROOT) -> dict[str, int]:
    """Land every committed table. `until` stops after a gate. Returns the rows added per raw table."""
    now = now or datetime.now(UTC).replace(tzinfo=None)
    database.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(database))
    try:
        con.execute(f"create schema if not exists {SCHEMA}")
        return {s.table: land_file(con, s, until, now, root) for s in SOURCES}
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--until", help="stop after this gate, for example 2B")
    parser.add_argument("--database", type=Path, default=DATABASE)
    args = parser.parse_args()
    added = land(args.database, args.until)
    for table, rows in added.items():
        print(f"{SCHEMA}.{table}: {rows} rows added")
    print(f"{sum(added.values())} rows added to {args.database}")


if __name__ == "__main__":
    main()
