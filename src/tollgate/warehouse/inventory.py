"""Build the warehouse and count what it holds: models, tests, rows. The gate's report reads these counts.

Run it: `python -m tollgate.warehouse.inventory`. It writes results/warehouse/build.json.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import duckdb

from tollgate import results
from tollgate.warehouse import DATABASE, WAREHOUSE
from tollgate.warehouse import dbt as D

SCHEMAS = ("raw", "seeds", "staging", "intermediate", "marts")


def counted(counter: Counter) -> dict:
    return dict(sorted(counter.items()))


def inventory(database: Path = DATABASE, target: Path | None = None) -> dict:
    """What one build made. It runs `dbt build`, so every model is fresh and every test has just run."""
    target = target or WAREHOUSE / "target"
    D.dbt("build", database=database, target=target)
    ran = json.loads((target / "run_results.json").read_text())["results"]
    manifest = json.loads((target / "manifest.json").read_text())
    nodes = list(manifest["nodes"].values())
    models = [n for n in nodes if n["resource_type"] == "model"]
    tests = [n for n in nodes if n["resource_type"] == "test"]
    marts = [n for n in models if n["fqn"][1] == "marts"]
    with duckdb.connect(str(database), read_only=True) as con:
        tables = con.execute("select table_schema, table_name from information_schema.tables "
                             "where table_schema in ? order by 1, 2", [list(SCHEMAS)]).fetchall()
        rows = {schema: {} for schema in SCHEMAS}
        for schema, table in tables:
            rows[schema][table] = con.execute(f'select count(*) from "{schema}"."{table}"').fetchone()[0]
    return {
        "versions": {"dbt": manifest["metadata"]["dbt_version"], "adapter": manifest["metadata"]["adapter_type"],
                     "duckdb": duckdb.__version__},
        "sources": len(manifest["sources"]),
        "seeds": sum(1 for n in nodes if n["resource_type"] == "seed"),
        "models": {"all": len(models), "by_layer": counted(Counter(n["fqn"][1] for n in models)),
                   "by_kind": counted(Counter(n["config"]["materialized"] for n in models))},
        "marts": {"all": len(marts), "with_a_contract": sum(1 for n in marts if n["config"]["contract"]["enforced"]),
                  "columns": sum(len(n["columns"]) for n in marts),
                  "columns_with_a_description": sum(1 for n in marts for c in n["columns"].values()
                                                    if c["description"].strip())},
        "data_tests": {"all": len(tests),
                       "generic": counted(Counter(n["test_metadata"]["name"] for n in tests if n.get("test_metadata"))),
                       "singular": sorted(n["name"] for n in tests if not n.get("test_metadata"))},
        "unit_tests": sorted(u["name"] for u in manifest["unit_tests"].values()),
        "analyses": counted(Counter(n["fqn"][2] for n in nodes if n["resource_type"] == "analysis")),
        "macros_of_this_project": sum(1 for m in manifest["macros"].values() if m["package_name"] == D.PROJECT),
        "build": counted(Counter(f"{r['unique_id'].split('.')[0]}: {r['status']}" for r in ran)),
        "build_nodes": len(ran),
        "rows": rows,
    }


def main() -> None:
    found = inventory()
    results.Run(__file__).write("warehouse/build", found)
    print(json.dumps({k: v for k, v in found.items() if k != "rows"}, indent=1)[:2500])


if __name__ == "__main__":
    main()
