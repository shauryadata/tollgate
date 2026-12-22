"""Turn the committed pilot tables into results/live/pilot.json and results/live/plan.json.

Reads only what is in git: results/live/pilot_*.csv, configs/live.toml, and configs/live_manifest.csv.
"""

from tollgate.live.bank import load_manifest
from tollgate.live.config import load_config
from tollgate.live.report import load_tables, pilot, plan_grid, recommend
from tollgate.results import Run

EXTRA_ARM = "opus-med"  # the arm that P1 leaves out
MMLU, CODE, LIMIT = 2000, 300, 60  # the recommended plan, and the monthly limit it has to fit


def build() -> tuple[dict, dict]:
    config, tables = load_config(), load_tables()
    result = pilot(tables, config, load_manifest(), EXTRA_ARM)
    plan = plan_grid(tables["pilot_scores"], config, EXTRA_ARM)
    return result, {**plan, "recommended": recommend(plan, result, MMLU, CODE, LIMIT)}


def main() -> None:
    run = Run(__file__)
    result, plan = build()
    run.write("live/pilot", result)
    run.write("live/plan", plan)
    print(plan["recommended"]["reason"])


if __name__ == "__main__":
    main()
