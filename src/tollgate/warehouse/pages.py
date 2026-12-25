"""Write docs/warehouse/NUMBERS.md: every number of Gate 3A's report, from the results files of the warehouse.

Run it after `python -m tollgate.warehouse.inventory`, `parity --write` and `incremental`:
`python -m tollgate.warehouse.pages`. A test fails if the page differs from what the results files give.
"""

from __future__ import annotations

from tollgate import results
from tollgate.paths import ROOT
from tollgate.warehouse import parity, sections
from tollgate.warehouse.land import SOURCES

PAGE = ROOT / "docs" / "warehouse" / "NUMBERS.md"
LAYERS = ("staging", "intermediate", "marts")
BUILT_AS = {"incremental": "Models built incrementally", "table": "Models built as a table",
            "view": "Models built as a view"}


def number(value) -> str:
    return f"{value:,}"


def small(value: float) -> str:
    """A relative difference. 0 means the same in every bit."""
    return "0" if value == 0 else f"{value:.1e}"


def table(header: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|",
            *("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows), ""]


def built(found: dict) -> list[str]:
    models, tests, marts = found["models"], found["data_tests"], found["marts"]
    rows = [
        ["dbt", found["versions"]["dbt"]], ["Adapter", found["versions"]["adapter"]],
        ["DuckDB", found["versions"]["duckdb"]],
        ["Sources, one raw table per committed file", found["sources"]], ["Seeds", found["seeds"]],
        ["Models", models["all"]],
        *[[f"Models in {layer}", models["by_layer"][layer]] for layer in LAYERS],
        *[[BUILT_AS[kind], n] for kind, n in models["by_kind"].items()],
        ["Marts with an enforced contract", f"{marts['with_a_contract']} of {marts['all']}"],
        ["Columns of marts with a description", f"{marts['columns_with_a_description']} of {marts['columns']}"],
        ["Data tests", tests["all"]],
        *[[f"Data tests of kind `{kind}`", n] for kind, n in tests["generic"].items()],
        ["Singular tests, the rules of the harness", len(tests["singular"])],
        ["Unit tests", len(found["unit_tests"])],
        *[[f"Analyses in `{folder}`", n] for folder, n in found["analyses"].items()],
        ["Macros of this project", found["macros_of_this_project"]],
        ["Nodes that one `dbt build` runs", found["build_nodes"]],
        *[[f"Result of the build, {kind}", n] for kind, n in found["build"].items()],
    ]
    lines = ["## What one build makes", "", "From `results/warehouse/build.json`.", "", *table(["What", "Count"], rows)]
    lines += ["The singular tests: " + ", ".join(f"`{name}`" for name in tests["singular"]) + ".", "",
              "The unit tests: " + ", ".join(f"`{name}`" for name in found["unit_tests"]) + ".", ""]
    files = {s.table: s.file for s in SOURCES}
    lines += ["## Rows", "", "The raw tables, as landed.", "",
              *table(["Raw table", "File", "Rows"],
                     [[f"`raw.{name}`", f"`{files[name]}`", number(n)] for name, n in found["rows"]["raw"].items()]),
              f"All raw tables together hold {number(sum(found['rows']['raw'].values()))} rows.", "",
              "The marts.", "",
              *table(["Mart", "Rows"], [[f"`{name}`", number(n)] for name, n in found["rows"]["marts"].items()])]
    return lines


def checks(found: dict) -> list[str]:
    rows = [[c["check"], c["what"], c["must_equal"], ", ".join(f"`{q}`" for q in c["queries"]), number(c["rows"]),
             number(c["values"]), small(c["largest_relative_difference"]), "equal" if c["passed"] else "DIFFERS"]
            for c in found["checks"]]
    return [
        "## Parity checks", "",
        "From `results/warehouse/parity.json`. Each check runs its queries on the marts and compares every row with",
        "the results file. A count, a text and a true or false must be the same. A number may differ by a relative",
        f"{found['tolerance']:g}. An exact 0 on one side and a number under {found['rounding_of_zero']:g} on the",
        "other count as the same. That last rule was added after the first run of P03 and P04 was known: a report",
        "holds 5.4e-20 where the warehouse has an exact 0, as the lower end of the interval of a share of 0.", "",
        *table(["Check", "What is rebuilt", "It must equal", "Queries in `warehouse/analyses/parity/`", "Rows",
                "Values", "Largest relative difference", "Result"], rows),
        f"{found['passed']} of {found['of']} checks are equal, on {number(found['values'])} values of "
        f"{number(found['rows'])} rows. The largest relative difference is "
        f"{small(found['largest_relative_difference'])}.", ""]


def registry() -> list[str]:
    ids = {c.id for c in parity.CHECKS}
    rows = [[i, title, f"Rebuilt by {verdict}" if verdict in ids else f"Not plain. {verdict}",
             sections.PARTLY.get(title, "")]
            for i, (title, verdict) in enumerate(sections.SECTIONS, start=1)]
    rebuilt = sum(1 for _, verdict in sections.SECTIONS if verdict in ids)
    return [
        "## Every section of `docs/live/NUMBERS.md`", "",
        f"The page of the live gates has {len(sections.SECTIONS)} sections. {rebuilt} are rebuilt from the marts by a",
        f"parity check, {len(sections.PARTLY)} of them in part. The other {len(sections.SECTIONS) - rebuilt} are not a",
        "plain count, mean, or sum, and the table says why. A test fails if the page has a section that is not here.",
        "", *table(["#", "Section", "What the warehouse does with it", "What is left out"], rows),
        "Checks without a section on that page:", "",
        *table(["Check", "Why"], [[check, why] for check, why in sections.NO_SECTION.items()])]


def two_builds(found: dict) -> list[str]:
    def rows_of(part: dict) -> list[list]:
        return [[f"`{m['mart']}`", number(m["rows"]), number(m["values"]), m["must_be"],
                 number(m["values_that_differ_in_their_last_digits"]), small(m["largest_relative_difference"]),
                 "same" if m["passed"] else "DIFFERS"] for m in part["marts"]]

    def total(part: dict) -> str:
        return (f"{part['passed']} of {part['of']} marts pass, on {number(part['values'])} values of "
                f"{number(part['rows'])} rows. {number(part['values_that_differ_in_their_last_digits'])} values are "
                f"not the same in every bit, and the largest relative difference is "
                f"{small(part['largest_relative_difference'])}.")

    header = ["Mart", "Rows", "Values", "It must be", "Values not the same in every bit",
              "Largest relative difference", "Result"]
    step, control = found["two_steps_against_from_nothing"], found["from_nothing_twice"]
    landed = found["rows_landed"]
    return [
        "## A build in two steps against a build from nothing", "",
        "From `results/warehouse/incremental.json`. Gates 2A and 2B are landed and built, then Gate 2C is landed and",
        f"built on top. The first landing brings {number(landed['2B'])} rows and the second "
        f"{number(landed['2C'])}. Landing either a second time brings {landed['2B again']} and "
        f"{landed['2C again']}. The fact holds {number(found['fact_rows_after_gates_2a_and_2b'])} answers after the "
        f"first build and {number(found['fact_rows_after_gate_2c'])} after the second. The load time of a row is "
        "not compared, because two loads have two times.", "",
        "Facts and dimensions must be the same in every value. The tables of the reports hold means, and they are",
        "compared at the tolerance of the parity checks. That split was made after the first comparison was known:",
        "it found means that differ in their last digits. The control below shows that two builds from nothing",
        "differ the same way. The counts of such values move a little from run to run.", "",
        *table(header, rows_of(step)), total(step), "",
        "The control: everything built from nothing a second time, and compared with the first build from nothing.",
        "What differs here does not come from building in steps.", "",
        *table(header, rows_of(control)), total(control), ""]


def report_tables() -> list[str]:
    """The two tables of the gate's report, without the columns that move from run to run. A test keeps them in step."""
    found, steps = results.read("warehouse/parity"), results.read("warehouse/incremental")
    checks_ = table(
        ["Check", "What is rebuilt", "It must equal", "Queries", "Rows", "Values", "Result"],
        [[c["check"], c["what"], c["must_equal"], ", ".join(f"`{q}`" for q in c["queries"]), number(c["rows"]),
          number(c["values"]), "equal" if c["passed"] else "DIFFERS"] for c in found["checks"]])
    marts = table(
        ["Mart", "Rows", "Values", "It must be", "Result"],
        [[f"`{m['mart']}`", number(m["rows"]), number(m["values"]), m["must_be"], "same" if m["passed"] else "DIFFERS"]
         for m in steps["two_steps_against_from_nothing"]["marts"]])
    return ["\n".join(checks_).strip(), "\n".join(marts).strip()]


def page() -> str:
    lines = [
        "# The warehouse in numbers", "",
        "Written by `python -m tollgate.warehouse.pages` from the results files in `results/warehouse/`. Do not edit",
        "it by hand. `make warehouse-report` writes those files and this page. Every number in",
        "`docs/gates/GATE-3A-REPORT.md` is on this page.", "",
        *built(results.read("warehouse/build")), *checks(results.read("warehouse/parity")),
        *two_builds(results.read("warehouse/incremental")), *registry()]
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    PAGE.write_text(page())
    print(PAGE)


if __name__ == "__main__":
    main()
