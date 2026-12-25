"""Step 4 of Gate 3A: a build in two steps gives the same marts as a build from nothing.

Land Gates 2A and 2B and build. Land Gate 2C and build again: the fact takes only the new rows. Then land everything
into a second file and build it from nothing. The facts and the dimensions must be the same in every value. A report
mart must be the same in every key, text and count, and in every number to the tolerance of the parity checks.

A mean is a sum of floating-point numbers, and such a sum depends on the order in which the numbers are added. The
engine adds them on several threads, in an order that is not fixed. So the last digits of a mean can differ between
two builds, and they do between two builds from nothing as well. The control below measures that, and the largest
difference is written down, so it is seen and not hidden.

Run it: `python -m tollgate.warehouse.incremental`. It writes results/warehouse/incremental.json.
"""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import duckdb

from tollgate import results
from tollgate.warehouse import parity
from tollgate.warehouse.dbt import PROJECT, dbt
from tollgate.warehouse.land import land

FACT = "fct_answers"
LOAD_TIME = "loaded_at"  # when the loader brought a row. Two loads have two times, so it is not compared
EXACT = ("fct_", "dim_")  # one row per thing, nothing summed: every value must be the same
FIRST = datetime(2026, 12, 25, 12)


def count(database: Path, table: str) -> int:
    with duckdb.connect(str(database), read_only=True) as con:
        return con.execute(f"select count(*) from {table}").fetchone()[0]


def build_both(folder: Path) -> SimpleNamespace:
    """The warehouse in two steps in `folder`/step, and from nothing in `folder`/full."""
    step, full = folder / "step" / "tollgate.duckdb", folder / "full" / "tollgate.duckdb"
    target = folder / "step" / "target"
    fact_sql = target / "compiled" / PROJECT / "models" / "marts" / f"{FACT}.sql"
    added, sql, facts = {}, {}, {}

    # Gates 2A and 2B first. The models are built, and dbt's tests wait for the whole of the data.
    added["2B"] = land(step, until="2B", now=FIRST)
    added["2B again"] = land(step, until="2B", now=FIRST + timedelta(minutes=1))
    dbt("seed", database=step, target=target)
    dbt("run", database=step, target=target)
    sql["first"], facts["first"] = fact_sql.read_text(), count(step, f"marts.{FACT}")

    # Then Gate 2C. The fact takes only the new rows. `build` also runs every test and every unit test.
    added["2C"] = land(step, now=FIRST + timedelta(hours=1))
    dbt("build", database=step, target=target)
    run_results = json.loads((target / "run_results.json").read_text())["results"]
    sql["second"], facts["second"] = fact_sql.read_text(), count(step, f"marts.{FACT}")
    added["2C again"] = land(step, now=FIRST + timedelta(hours=2))

    # Everything from nothing, into a second file.
    land(full, now=FIRST + timedelta(hours=3))
    dbt("build", database=full, target=folder / "full" / "target")
    return SimpleNamespace(step=step, full=full, target=target, added=added, sql=sql, facts=facts,
                           results=run_results)


def rows_of(con: duckdb.DuckDBPyConnection, mart: str) -> tuple[list[str], dict]:
    """Every row of a mart by its key, which is its first column. The load time is left out."""
    columns = [c[0] for c in con.execute(f"describe marts.{mart}").fetchall() if c[0] != LOAD_TIME]
    chosen = ", ".join(f'"{c}"' for c in columns)
    rows = con.execute(f"select {chosen} from marts.{mart}").fetchall()
    by_key = {row[0]: row for row in rows}
    if len(by_key) != len(rows):
        raise ValueError(f"{mart}: {columns[0]} is not its key")
    return columns, by_key


def compare(step: Path, full: Path) -> list[dict]:
    """Every mart of the two files, value by value."""
    out = []
    with duckdb.connect(str(step), read_only=True) as a, duckdb.connect(str(full), read_only=True) as b:
        marts = [r[0] for r in a.execute("select table_name from information_schema.tables "
                                         "where table_schema = 'marts' order by table_name").fetchall()]
        for mart in marts:
            (columns, ours), (columns_full, theirs) = rows_of(a, mart), rows_of(b, mart)
            problems = [] if columns == columns_full else ["the columns differ"]
            problems += [f"a row is in one file only: {key}" for key in sorted(ours.keys() ^ theirs.keys())[:5]]
            allowed = 0.0 if mart.startswith(EXACT) else parity.TOLERANCE
            values = not_the_same_bits = 0
            worst = 0.0
            for key in ours.keys() & theirs.keys():
                for column, got, want in zip(columns, ours[key], theirs[key], strict=True):
                    values += 1
                    if got == want:
                        continue
                    not_the_same_bits += 1
                    off = parity.difference(got, want) if isinstance(want, float) else float("inf")
                    if off > allowed or got is None:
                        problems.append(f"{key} {column}: {got!r} in two steps, {want!r} from nothing")
                    else:
                        worst = max(worst, off)
            out.append({"mart": mart, "rows": len(theirs), "values": values,
                        "must_be": "the same in every value" if allowed == 0 else f"within {allowed:g}",
                        "values_that_differ_in_their_last_digits": not_the_same_bits,
                        "largest_relative_difference": worst, "passed": not problems, "problems": problems[:20]})
    return out


def summary(found: list[dict]) -> dict:
    return {"marts": found, "passed": sum(r["passed"] for r in found), "of": len(found),
            "rows": sum(r["rows"] for r in found), "values": sum(r["values"] for r in found),
            "values_that_differ_in_their_last_digits": sum(r["values_that_differ_in_their_last_digits"] for r in found),
            "largest_relative_difference": max(r["largest_relative_difference"] for r in found)}


def show(found: list[dict]) -> None:
    for row in found:
        print(f"{'ok  ' if row['passed'] else 'FAIL'}  {row['mart']:<24} {row['rows']:>6} rows  {row['values']:>8} "
              f"values  {row['values_that_differ_in_their_last_digits']:>4} differ in their last digits, "
              f"at most {row['largest_relative_difference']:.1e}")
        for problem in row["problems"]:
            print(f"      {problem}")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        built = build_both(Path(folder))
        found = compare(built.step, built.full)
        # The control: everything from nothing a second time. What differs here is not from building in steps.
        again = Path(folder) / "again" / "tollgate.duckdb"
        land(again, now=FIRST + timedelta(hours=3))
        dbt("build", database=again, target=again.parent / "target")
        control = compare(built.full, again)
    print("In two steps against from nothing:")
    show(found)
    print("The control, from nothing twice:")
    show(control)
    results.Run(__file__).write("warehouse/incremental", {
        "fact_rows_after_gates_2a_and_2b": built.facts["first"], "fact_rows_after_gate_2c": built.facts["second"],
        "rows_landed": {name: sum(rows.values()) for name, rows in built.added.items()},
        "two_steps_against_from_nothing": summary(found), "from_nothing_twice": summary(control)})
    if not all(r["passed"] for r in found + control):
        raise SystemExit("two builds of the warehouse differ")


if __name__ == "__main__":
    main()
