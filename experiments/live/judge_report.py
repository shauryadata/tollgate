"""Turn the committed verdicts into results/live/judge_check.json.

Reads only what is in git: results/live/judge_verdicts.csv, results/live/pilot_scores.csv, and configs/live.toml.
"""

import pandas as pd

from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.judge import judge_check
from tollgate.live.report import load_tables
from tollgate.results import Run


def build() -> dict:
    return judge_check(pd.read_csv(LIVE_RESULTS / "judge_verdicts.csv"), load_tables()["pilot_scores"], load_config())


def main() -> None:
    run = Run(__file__)
    found = build()
    run.write("live/judge_check", found)
    agree = found["agreement"]
    print(f"the judge agrees with the grader on {agree['count']} of {agree['of']}, kappa {found['kappa']['value']:.3f}")


if __name__ == "__main__":
    main()
