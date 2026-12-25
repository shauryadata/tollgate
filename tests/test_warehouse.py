"""Gate 3A: the warehouse is built from nothing in a temporary file, tested by dbt, and compared with the reports.

One build serves every test here. It follows Step 4 of the gate: land Gates 2A and 2B and build, land Gate 2C and
build again, then build everything from nothing into a second file. Nothing is sent anywhere.
"""

import json
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timedelta

import duckdb
import pytest

from tollgate import results
from tollgate.live.config import load_config
from tollgate.paths import ROOT
from tollgate.warehouse import (
    PLAN_FILE,
    SEEDS,
    WAREHOUSE,
    incremental,
    pages,
    parity,
    plan,
    questions,
    sections,
    seeds,
)
from tollgate.warehouse.dbt import compiled, dbt
from tollgate.warehouse.land import SOURCES, land

NUMBERS = ROOT / "docs" / "live" / "NUMBERS.md"
WALKTHROUGH = ROOT / "docs" / "walkthroughs" / "GATE-3A-WALKTHROUGH.md"
REPORT = ROOT / "docs" / "gates" / "GATE-3A-REPORT.md"
FACT, LOAD_TIME = incremental.FACT, incremental.LOAD_TIME
PASSED = {"pass", "success"}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    found = incremental.build_both(tmp_path_factory.mktemp("warehouse"))
    dbt("compile", database=found.step, target=found.target)
    nodes = json.loads((found.target / "manifest.json").read_text())["nodes"].values()
    found.marts = {n["name"]: n for n in nodes if n["resource_type"] == "model" and n["fqn"][1] == "marts"}
    found.analyses = [n for n in nodes if n["resource_type"] == "analysis"]
    found.parity = {row["check"]: row for row in parity.run(found.step, compiled(found.target))}
    found.same = {row["mart"]: row for row in incremental.compare(found.step, found.full)}
    return found


# dbt's own tests


def test_every_dbt_test_passes(built):
    kinds = {}
    for result in built.results:
        assert result["status"] in PASSED, f"{result['unique_id']}: {result['status']}"
        kind = result["unique_id"].split(".")[0]
        kinds[kind] = kinds.get(kind, 0) + 1
    assert kinds["test"] >= 258 and kinds["unit_test"] >= 4 and kinds["model"] == 44 and kinds["seed"] == 10


def test_every_mart_has_a_contract(built):
    assert len(built.marts) == 19
    for name, mart in built.marts.items():
        assert mart["config"]["contract"]["enforced"], name
        for column, spec in mart["columns"].items():
            assert spec["data_type"] and spec["description"].strip(), f"{name}.{column}"


def test_no_mart_reports_a_gain_and_the_plan_is_named_in_sample(built):
    for name, mart in built.marts.items():
        for column in mart["columns"]:
            assert "gain" not in column and "saving" not in column, f"{name}.{column}"
    fitted = {c: spec for c, spec in built.marts["mart_plan_in_use"]["columns"].items() if "in_sample" in c}
    assert set(fitted) == {"quality_in_sample_share", "list_cost_in_sample_usd"}
    assert all("in sample" in spec["description"].lower() for spec in fitted.values())


# Step 4: the incremental build gives the same tables as a build from nothing


def test_the_second_build_takes_only_the_new_rows(built):
    assert "already_here" not in built.sql["first"]  # the first build takes every row
    assert "already_here" in built.sql["second"]  # the second takes the rows that were landed after the newest
    scores = ("pilot_scores", "eval_scores", "eval_token_limit")
    assert built.facts["first"] == sum(built.added["2B"][t] for t in scores)
    assert built.facts["second"] - built.facts["first"] == built.added["2C"]["eval_scores"] > 0
    with duckdb.connect(str(built.step), read_only=True) as con:
        loads = con.execute(f"select gate, count(distinct {LOAD_TIME}), max({LOAD_TIME}) from marts.{FACT} "
                            "group by gate").fetchall()
    times, newest = {gate: n for gate, n, _ in loads}, {gate: moment for gate, _, moment in loads}
    assert times == {"2A": 1, "2B": 1, "2C": 1} and newest["2C"] > newest["2B"] == newest["2A"]


def test_two_steps_and_a_build_from_nothing_give_the_same_marts(built):
    assert set(built.same) == set(built.marts)
    for mart, found in built.same.items():
        assert found["passed"], f"{mart}: " + "; ".join(found["problems"])
        assert found["rows"] > 0
        if mart.startswith(incremental.EXACT):
            assert found["values_that_differ_in_their_last_digits"] == 0, mart
    assert max(found["largest_relative_difference"] for found in built.same.values()) <= parity.TOLERANCE


# Step 5: the marts equal the reports


@pytest.mark.parametrize("check", [c.id for c in parity.CHECKS])
def test_a_mart_equals_its_report(built, check):
    found = built.parity[check]
    assert found["passed"], "\n".join(found["problems"])
    assert found["values"] > 0 and found["largest_relative_difference"] <= parity.TOLERANCE


def test_every_section_of_the_numbers_page_is_in_the_registry():
    titles = [line[3:].strip() for line in NUMBERS.read_text().splitlines() if line.startswith("## ")]
    assert titles == [title for title, _ in sections.SECTIONS]
    checks = {c.id for c in parity.CHECKS}
    reasons = {sections.HELD_OUT, sections.SHADOW, sections.PROJECTION, sections.QUANTILE, sections.NOT_IN_GIT,
               sections.FLAGS}
    for title, verdict in sections.SECTIONS:
        assert verdict in checks or verdict in reasons, title
    used = {verdict for _, verdict in sections.SECTIONS} & checks
    assert used | set(sections.NO_SECTION) == checks and not used & set(sections.NO_SECTION)
    assert set(sections.PARTLY) <= {title for title, verdict in sections.SECTIONS if verdict in checks}


def test_parity_queries_and_questions_read_marts_only(built):
    assert len(built.analyses) >= 45
    for analysis in built.analyses:
        read = analysis["depends_on"]["nodes"]
        assert read, analysis["name"]
        for node in read:
            assert node.split(".")[-1] in built.marts, f"{analysis['name']} reads {node}"


def test_every_parity_query_belongs_to_a_check(built):
    in_checks = {part.query for check in parity.CHECKS for part in check.parts}
    on_disk = {file.stem for file in (WAREHOUSE / "analyses" / "parity").glob("*.sql")}
    assert in_checks == on_disk


# Step 2: the loader, the seeds, the plan table


def test_the_loader_stops_after_a_gate_and_loads_nothing_twice(built):
    until_2b, the_rest = built.added["2B"], built.added["2C"]
    assert not any(built.added["2B again"].values()) and not any(built.added["2C again"].values())
    for table in ("effort_spend", "effort_plans", "public_tests", "category_plan"):
        assert until_2b[table] == 0 < the_rest[table], table
    assert until_2b["eval_scores"] > 0 < the_rest["eval_scores"]
    config = load_config()
    with duckdb.connect(str(built.step), read_only=True) as con:
        for source in SOURCES:
            landed = con.execute(f"select count(*), count(distinct _row), min(_row), max(_row), "
                                 f"count(distinct _file_sha256) from raw.{source.table}").fetchone()
            lines = sum(1 for _ in (ROOT / source.file).open()) - 1
            assert landed == (lines, lines, 1, lines, 1), source.table
            assert until_2b[source.table] + the_rest[source.table] == lines, source.table
        late = con.execute("select distinct run from raw.eval_scores where _loaded_at > "
                           "(select min(_loaded_at) from raw.eval_scores)").fetchall()
    assert late and {config.runs[run].gate for (run,) in late} == {"2C"}


def test_a_changed_file_is_loaded_again_whole(tmp_path):
    for source in SOURCES:
        (tmp_path / source.file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / source.file, tmp_path / source.file)
    database, moment = tmp_path / "w.duckdb", datetime(2026, 12, 25, 12)
    before = land(database, now=moment, root=tmp_path)
    flags = tmp_path / "configs" / "live_flags.csv"
    lines = flags.read_text().splitlines()
    flags.write_text("\n".join([*lines, lines[-1].replace(lines[-1].split(",")[0], "made_up_task")]) + "\n")
    after = land(database, now=moment + timedelta(hours=1), root=tmp_path)
    assert after["live_flags"] == before["live_flags"] + 1
    assert not any(rows for table, rows in after.items() if table != "live_flags")
    assert incremental.count(database, "raw.live_flags") == before["live_flags"] + 1


def test_the_seeds_equal_the_config_and_the_code():
    tables = seeds.tables()
    assert {file.stem for file in SEEDS.glob("*.csv")} == set(tables)
    for name, seed in tables.items():
        assert (SEEDS / f"{name}.csv").read_text() == seeds.as_csv(seed), name
    config = load_config()
    arms = dict(zip(*[[row[i] for row in tables["seed_arms"][1]] for i in (0, 1)], strict=True))
    assert arms == {name: arm.model for name, arm in config.arms.items()}


def test_the_plan_table_equals_the_routing_code(tmp_path):
    assert plan.write(tmp_path / "category_plan.csv").read_text() == PLAN_FILE.read_text()


# Step 6: the questions


def test_the_questions_page_holds_what_the_warehouse_gives(built):
    written = results.read(questions.RESULT)["questions"]
    found = questions.run(built.step, compiled(built.target))
    assert 8 <= len(found) <= 10
    assert [q["id"] for q in found] == [q["id"] for q in written]
    for now, then in zip(found, written, strict=True):
        for part in ("question", "read_it", "sql", "columns"):
            assert now[part] == then[part], f"{now['id']}: {part}. Run `make warehouse-report`."
        assert len(now["rows"]) == len(then["rows"]) > 0, now["id"]
        for row, kept in zip(now["rows"], then["rows"], strict=True):
            for column, got, want in zip(now["columns"], row, kept, strict=True):
                assert parity.difference(got, want) <= parity.TOLERANCE, f"{now['id']} {column}: {got} and {want}"
    assert questions.PAGE.read_text() == questions.page(written)


def test_the_walkthrough_shows_the_first_queries_with_their_answers(built):
    written = results.read(questions.FIRST_RESULT)["questions"]
    found = questions.run(built.step, compiled(built.target), questions.FIRST_QUERIES)
    assert len(found) == len(written) == 5
    text = WALKTHROUGH.read_text()
    for now, then in zip(found, written, strict=True):
        assert (now["id"], now["sql"], now["columns"]) == (then["id"], then["sql"], then["columns"])
        assert len(now["rows"]) == len(then["rows"]) > 0
        for row, kept in zip(now["rows"], then["rows"], strict=True):
            assert all(parity.difference(got, want) <= parity.TOLERANCE for got, want in zip(row, kept, strict=True))
        assert then["sql"] in text, then["id"]
        assert questions.as_table(then["columns"], then["rows"]) in text, then["id"]


# The numbers of the report


def test_the_numbers_page_is_made_from_the_results_files(built):
    assert pages.PAGE.read_text() == pages.page(), "Run `make warehouse-report`."
    written = results.read("warehouse/parity")
    assert written["passed"] == written["of"] == len(parity.CHECKS)
    for check in written["checks"]:
        now = built.parity[check["check"]]
        assert (check["queries"], check["rows"], check["values"]) == (now["queries"], now["rows"], now["values"])
    marts = {mart: found["rows"] for mart, found in built.same.items()}
    kept = results.read("warehouse/incremental")
    assert kept["fact_rows_after_gates_2a_and_2b"] == built.facts["first"]
    assert kept["fact_rows_after_gate_2c"] == built.facts["second"]
    for part in ("two_steps_against_from_nothing", "from_nothing_twice"):
        assert kept[part]["passed"] == kept[part]["of"] == len(marts)
        assert {m["mart"]: m["rows"] for m in kept[part]["marts"]} == marts
    build = results.read("warehouse/build")
    ran = Counter(f"{r['unique_id'].split('.')[0]}: {r['status']}" for r in built.results)
    assert build["build"] == dict(ran) and build["rows"]["marts"] == marts
    assert build["marts"]["columns"] == build["marts"]["columns_with_a_description"]
    assert build["analyses"] == dict(Counter(a["fqn"][2] for a in built.analyses))


def test_the_report_has_the_tables_of_the_results_files():
    text = REPORT.read_text()
    for part in pages.report_tables():
        assert part in text, "The report's tables are not what the results files hold."


# The rules of the gate that a file can show


def test_the_database_stays_out_of_git_and_dbt_sends_nothing_home():
    ignored = subprocess.run(["git", "check-ignore", "-q", "warehouse/tollgate.duckdb"], cwd=ROOT)
    assert ignored.returncode == 0
    assert "send_anonymous_usage_stats: false" in (WAREHOUSE / "dbt_project.yml").read_text()
