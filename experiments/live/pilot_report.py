"""Turn the committed pilot tables into results/live/pilot.json and results/live/plan.json.

Reads only what is in git: results/live/pilot_*.csv, configs/live.toml, and configs/live_manifest.csv.
"""

from tollgate.live.bank import load_manifest
from tollgate.live.config import load_config
from tollgate.live.report import load_tables, pilot, plan_grid
from tollgate.results import Run

EXTRA_ARM = "opus-med"  # the arm that P1 leaves out


def main() -> None:
    config, manifest, tables = load_config(), load_manifest(), load_tables()
    run = Run(__file__)
    run.write("live/pilot", pilot(tables, config, manifest, EXTRA_ARM))
    run.write("live/plan", plan_grid(tables["pilot_scores"], config, EXTRA_ARM))


if __name__ == "__main__":
    main()
