"""Gate 3A: the committed tables of the live gates as a warehouse on DuckDB. It reads them and changes none."""

from tollgate.paths import RESULTS, ROOT

WAREHOUSE = ROOT / "warehouse"
DATABASE = WAREHOUSE / "tollgate.duckdb"
SEEDS = WAREHOUSE / "seeds"
PLAN_FILE = RESULTS / "warehouse" / "category_plan.csv"
