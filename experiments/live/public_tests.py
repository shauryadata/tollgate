"""Run the public tests of the coding tasks on the probes' code. Writes results/live/public_tests.csv.

    python experiments/live/public_tests.py cal          the calibration tasks only
    python experiments/live/public_tests.py cal eval     all of them

Sends no request and costs nothing. It needs Docker, the grading image, and the test files. The outcomes are signals
for the escalation router of Gate 2C. No hidden test is run and no grade is read. What was already run is not run
again, and the table holds the splits that are named.
"""

import sys
import time

from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.escalation import PROBE, SECOND_PROBE
from tollgate.live.public_tests import from_record, run
from tollgate.live.store import Store


def main(splits: tuple[str, ...]) -> None:
    if not splits or not set(splits) <= {"cal", "eval"}:
        raise SystemExit(__doc__)
    config = load_config()
    store, start = Store(config.caps["gate"]), time.time()
    for split in splits:
        found = run(config, store, (PROBE, SECOND_PROBE), split, say=lambda line: print(line, flush=True))
        print(f"{split}: {len(found)} answers, {int(found['ran'].sum())} ran, {int(found['all_passed'].sum())} passed "
              f"every public test, {int(found['timed_out'].sum())} hit the time limit")
    table = from_record(config, store, (PROBE, SECOND_PROBE), splits)
    table.to_csv(LIVE_RESULTS / "public_tests.csv", index=False, float_format="%.10g", lineterminator="\n")
    print(f"wrote results/live/public_tests.csv, {len(table)} rows, {time.time() - start:.0f} s")


if __name__ == "__main__":
    main(tuple(sys.argv[1:]))
