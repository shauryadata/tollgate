"""Run the questions of Step 6 on the built warehouse and write them down with their answers.

Each question is one query in warehouse/analyses/questions/. Its first lines say what is asked and how to read the
answer. A query reads marts only. The page shows the SQL as the engine runs it, after dbt has filled in the names.

Run it after a build: `python -m tollgate.warehouse.questions`. It writes results/warehouse/questions.json and
docs/warehouse/QUESTIONS.md. The page is made from the results file, so its numbers are the file's numbers.
It also runs the five first queries of the walkthrough and writes results/warehouse/first_queries.json.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

import duckdb

from tollgate import results
from tollgate.paths import ROOT
from tollgate.warehouse import DATABASE, WAREHOUSE
from tollgate.warehouse import dbt as D
from tollgate.warehouse.query import shown

ANALYSES = WAREHOUSE / "analyses"
PAGE = ROOT / "docs" / "warehouse" / "QUESTIONS.md"
QUESTIONS, RESULT = "questions", "warehouse/questions"
# Five short queries for the walkthrough of the gate, from a plain count to a window function. The walkthrough
# shows them with their answers, and a test keeps the two in step.
FIRST_QUERIES, FIRST_RESULT = "first_queries", "warehouse/first_queries"
ASKED, READ = "-- Question: ", "-- Read it: "
QUOTED_NAME = re.compile(r'"[^"]+"\."marts"\."([a-z_0-9]+)"')


def header(sql: str) -> tuple[str, str, str]:
    """What is asked, how to read the answer, and the query without those lines."""
    lines = sql.strip().splitlines()
    notes = []
    while lines and lines[0].startswith("--"):
        notes.append(lines.pop(0))
    if not notes or not notes[0].startswith(ASKED):
        raise ValueError(f"a question starts with `{ASKED.strip()}`")
    text = " ".join(line[3:].strip() for line in notes)
    asked, _, read = text.partition(READ[3:])
    return asked.removeprefix(ASKED[3:]).strip(), read.strip(), "\n".join(lines).strip()


def plain(value):
    """A value of a row as a results file holds it."""
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


def run(database: Path = DATABASE, compiled: Path | None = None, kind: str = QUESTIONS) -> list[dict]:
    """Every query of one folder on one built warehouse. `compiled` is where `dbt compile` wrote the analyses."""
    folder = (compiled or D.compiled()) / kind
    out = []
    with duckdb.connect(str(database), read_only=True) as con:
        for file in sorted((ANALYSES / kind).glob("*.sql")):
            asked, read, _ = header(file.read_text())
            _, _, sql = header((folder / file.name).read_text())
            cursor = con.execute(sql)
            out.append({"id": file.stem, "file": str(file.relative_to(ROOT)), "question": asked, "read_it": read,
                        "sql": QUOTED_NAME.sub(r"marts.\1", sql), "columns": [c[0] for c in cursor.description],
                        "rows": [[plain(v) for v in row] for row in cursor.fetchall()]})
    return out


def as_table(columns: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(columns) + " |", "|" + "|".join("---" for _ in columns) + "|"]
    lines += ["| " + " | ".join(shown(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def page(found: list[dict]) -> str:
    parts = [
        "# Ten questions of someone who pays the bill",
        "",
        "Each question is one SQL query on the marts of the warehouse. This page is written by",
        "`python -m tollgate.warehouse.questions` from `results/warehouse/questions.json`. Do not edit it by hand.",
        "",
        "Every dollar is a list price of the answers that Gates 2A, 2B and 2C collected. A table describes those",
        "answers. It is not a forecast, and no table here is a held-out result. The held-out results are in",
        "`docs/gates/GATE-2B-REPORT.md` and `docs/gates/GATE-2C-REPORT.md`.",
        "",
        "To run a query yourself, build the warehouse with `make warehouse`, open the prompt with",
        "`make warehouse-sql`, and paste the query with a semicolon after it.",
        "",
    ]
    parts += [f"{i}. [{q['question']}](#{i})" for i, q in enumerate(found, start=1)]
    for i, q in enumerate(found, start=1):
        parts += ["", f'## <a id="{i}"></a>{i}. {q["question"]}', "", q["read_it"], "", f"The query is `{q['file']}`.",
                  "", "```sql", q["sql"], "```", "", as_table(q["columns"], q["rows"])]
    return "\n".join(parts) + "\n"


def main() -> None:
    D.dbt("compile")
    results.Run(__file__).write(RESULT, {"questions": run()})
    results.Run(__file__).write(FIRST_RESULT, {"questions": run(kind=FIRST_QUERIES)})
    PAGE.write_text(page(results.read(RESULT)["questions"]))
    print(PAGE)


if __name__ == "__main__":
    main()
