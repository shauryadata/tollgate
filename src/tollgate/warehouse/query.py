"""Type a query and see its rows. The warehouse is opened read-only, so nothing typed here can change it.

`python -m tollgate.warehouse.query "select count(*) from marts.fct_answers"` runs one query.
`python -m tollgate.warehouse.query` opens a prompt. A query ends with a semicolon. An empty line or `exit` leaves.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import duckdb

from tollgate.warehouse import DATABASE

MOST_ROWS = 40


def shown(value) -> str:
    """A value as a person reads it. A number keeps at most six decimals and loses its trailing zeros."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float | Decimal):
        text = f"{value:,.6f}".rstrip("0").rstrip(".")
        return "0" if text in ("-0", "") else text
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def table(columns: list[str], rows: list[tuple], most: int | None = MOST_ROWS) -> str:
    """The rows as a table of plain text. Numbers stand to the right."""
    cells = [[shown(v) for v in row] for row in (rows if most is None else rows[:most])]
    widths = [max(len(c), *(len(r[i]) for r in cells)) if cells else len(c) for i, c in enumerate(columns)]
    numeric = [all(isinstance(r[i], int | float | Decimal) or r[i] is None for r in rows) for i in range(len(columns))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(columns, widths, strict=True)),
             "  ".join("-" * w for w in widths)]
    lines += ["  ".join(v.rjust(w) if right else v.ljust(w) for v, w, right in zip(r, widths, numeric, strict=True))
              for r in cells]
    if most is not None and len(rows) > most:
        lines.append(f"... {len(rows) - most:,} more rows")
    return "\n".join(line.rstrip() for line in lines)


def run(con: duckdb.DuckDBPyConnection, sql: str) -> str:
    try:
        cursor = con.execute(sql)
    except duckdb.Error as problem:
        return f"The query did not run: {problem}"
    if cursor.description is None:
        return "Done."
    rows = cursor.fetchall()
    return f"{table([c[0] for c in cursor.description], rows)}\n({len(rows):,} rows)"


def main(database: Path = DATABASE) -> None:
    if not database.exists():
        sys.exit(f"{database} is not there yet. `make warehouse` builds it.")
    with duckdb.connect(str(database), read_only=True) as con:
        if len(sys.argv) > 1:
            print(run(con, " ".join(sys.argv[1:])))
            return
        print("The warehouse, read-only. End a query with a semicolon. An empty line or `exit` leaves.\n"
              "The tables: select table_schema, table_name from information_schema.tables order by 1, 2;")
        typed: list[str] = []
        while True:
            try:
                line = input("sql> " if not typed else "...> ")
            except EOFError:
                break
            if not typed and line.strip().rstrip(";") in ("", "exit", "quit"):
                break
            typed.append(line)
            if line.rstrip().endswith(";"):
                print(run(con, "\n".join(typed)), end="\n\n")
                typed = []


if __name__ == "__main__":
    main()
