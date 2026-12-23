"""Write configs/live_flags.csv: the tasks whose own text shows a fault in the benchmark.

The rules are in tollgate.live.flags and read only the task. The list was committed before the first evaluation
request of Gate 2B. Flagged tasks stay in every result, and each headline is also given without them. The two tasks
that Gate 2A could only find by looking at answers have a flag of their own, which is used in one extra row.

Needs the local bank extract, because prompts and tests are not in git.
"""

import json
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from tollgate import results
from tollgate.live import flags as F
from tollgate.live.bank import load_bank, load_manifest
from tollgate.live.code_grader import load_sample
from tollgate.live.config import FLAGS_FILE, MMLU_IN_USE


def tasks_in_use() -> pd.DataFrame:
    """Every calibration task, all coding tasks, and the first evaluation tasks of MMLU-Pro."""
    m = load_manifest()
    return m[(m["split"] == "cal") | (m["family"] == "livecodebench") | (m["order"] < MMLU_IN_USE)]


def malformed(task: str) -> bool:
    sample = json.loads(load_sample(task)[0])
    # A program that reads standard input gets plain text, which has no shape.
    return bool(sample["fn_name"] and F.odd_tests(sample))


def known_from_answers(caught: set[str]) -> list[str]:
    """The faults on record from Gate 2A that no text rule catches."""
    found = results.read("live/disputed_tasks")
    known = {k["task_id"] for k in found["answer_keys"]} | set(found["passed_by_no_model"]["tasks"])
    return sorted(known - caught)


def main() -> None:
    tasks = tasks_in_use()
    prompts = load_bank("tasks").set_index("task_id")["prompt"].loc[tasks["task_id"]]
    family = tasks.set_index("task_id")["family"]
    rows = []
    for task, prompt in prompts.items():
        if family[task] == "livecodebench":
            rows += [(task, flag)] if (flag := F.accepts_several(prompt)) else []
        else:
            options = F.options(prompt)
            rows += [(task, flag) for flag, hit in ((F.DAMAGED, F.damaged_options(options)),
                                                    (F.DUPLICATE, F.duplicate_options(options))) if hit]
    coding = family.index[family == "livecodebench"]
    with ProcessPoolExecutor(4) as pool:
        rows += [(task, F.MALFORMED) for task, odd in zip(coding, pool.map(malformed, coding, chunksize=4), strict=True)
                 if odd]
    rows += [(task, F.FROM_ANSWERS) for task in known_from_answers({t for t, _ in rows})]
    place = {t: i for i, t in enumerate(tasks["task_id"])}
    table = pd.DataFrame(rows, columns=["task_id", "flag"]).sort_values(["task_id", "flag"], key=lambda c: (
        c.map(place) if c.name == "task_id" else c)).reset_index(drop=True)
    table["rule"] = table["flag"].map(F.RULES)
    table.to_csv(FLAGS_FILE, index=False, lineterminator="\n")
    split = tasks.set_index("task_id")["split"]
    print(f"{len(tasks)} tasks read, {table['task_id'].nunique()} flagged")
    print(table.groupby([table["flag"], table["task_id"].map(split).rename("split")]).size().to_string())


if __name__ == "__main__":
    main()
