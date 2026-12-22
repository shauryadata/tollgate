"""Find tasks where the benchmark is wrong and not the model. Writes results/live/disputed_tasks.json.

No score changes because of this file. But a task that nobody can pass lowers every arm, and a wrong key rewards
the arm that makes the expected mistake. So the report has to say how many such tasks the pilot had.

1. Two MMLU-Pro answer keys that a formula can settle. opus-xhigh missed both.
2. Coding tests whose input has another shape than the rest of their task. They crash a right program.
3. Coding tasks that accept several answers. LiveCodeBench compares with one stored answer, so a right program can
   fail. For the ones that no model passed, the refused output is checked against the task's own rules.

Needs the local bank extract and the local grading records. Only the result is in git.
"""

import itertools
import json
import math
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import pandas as pd
from scipy.constants import hbar

from tollgate.live.bank import load_bank, load_manifest
from tollgate.live.code_grader import CODE_VERSION, load_sample
from tollgate.live.report import load_tables
from tollgate.paths import DATA
from tollgate.results import Run

GAMMA_13C = 6.728284e7  # rad/(s T), from the IUPAC table of nuclear spin properties
FORMULAS = {
    "mmlu_pro:3725": ("magnetic moment of a carbon-13 nucleus: gamma * hbar * sqrt(I * (I + 1)), I = 1/2, in J/T",
                      GAMMA_13C * hbar * math.sqrt(0.5 * 1.5)),
    "mmlu_pro:9685": ("peak wavelength at 300 K by Wien's law, from the question's own 500 nm at 6,000 K, in m",
                      500e-9 * 6000 / 300),
}
UNITS = {"nm": 1e-9, "mm": 1e-3, "cm": 1e-2, "m": 1.0, "J T-1": 1.0}
OPTION = re.compile(r"^([A-J])\. ([\d.,]+)(?: x 10\^(-?\d+))? (.+)$", re.M)
SEVERAL = re.compile(r"\bmultiple\b[^.\n]*\bany (?:one )?of them\b", re.I)
REFUSED = re.compile(r"output_line_idx=(\d+): (.*) != ")


def quantities(question: str) -> dict[str, float]:
    """The options that are a number with a known unit."""
    return {letter: float(number.replace(",", "")) * 10 ** int(power or 0) * UNITS[unit.strip()]
            for letter, number, power, unit in OPTION.findall(question) if unit.strip() in UNITS}


def answer_keys(scores: pd.DataFrame) -> list[dict]:
    tasks, out = load_bank("tasks", "cal").set_index("task_id"), []
    first = scores[scores["run"] == "p1"]
    for task, (what, value) in FORMULAS.items():
        prompt, key = tasks.at[task, "prompt"], json.loads(tasks.at[task, "evaluation"])["answer"]
        options = quantities(prompt[prompt.rfind("Question:"):])
        best = min(options, key=lambda k: abs(math.log(options[k] / value)))
        chose = first[(first["task_id"] == task) & (first["parsed_answer"] == best)]["arm"]
        out.append({"task_id": task, "formula": what, "value": value, "letter_by_formula": best,
                    "option_over_formula": options[best] / value, "letter_in_key": key,
                    "key_over_formula": options[key] / value if key in options else None,
                    "arms_that_chose_the_formula": sorted(chose)})
    return out


def shape(value):
    """What a JSON value is made of. An empty list can stand for a list of anything."""
    if isinstance(value, list):
        inside = {json.dumps(shape(v)) for v in value} - {json.dumps([])}
        return [json.loads(s) for s in sorted(inside)]
    return "number" if isinstance(value, (int, float)) and not isinstance(value, bool) else type(value).__name__


def fits(a, b) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return not a or not b or all(any(fits(x, y) for y in b) for x in a)
    return a == b


def odd_tests(sample: dict) -> list[int]:
    """The tests, counted from 1, whose arguments are not built like those of most tests of the task."""
    shapes = [[shape(json.loads(line)) for line in text.split("\n")] for text in sample["inputs"]]
    usual = json.loads(Counter(map(json.dumps, shapes)).most_common(1)[0][0])
    return [i for i, mine in enumerate(shapes, 1)
            if len(mine) != len(usual) or not all(map(fits, mine, usual))]


def malformed(task: str) -> dict | None:
    sample = json.loads(load_sample(task)[0])
    if not sample["fn_name"]:  # a program that reads standard input gets plain text, which has no shape
        return None
    return {"task_id": task, "tests": len(sample["inputs"]), "malformed": odd_tests(sample)}


def valid_reading_order(given: str, line: str, case: int) -> bool:
    """Every book that book 1 needs, once each, and none before the books that it needs itself."""
    needs = {i: set(map(int, row.split()[1:])) for i, row in enumerate(given.strip().split("\n")[1:], 1)}
    wanted, todo = set(), [1]
    while todo:
        new = needs[todo.pop()] - wanted
        wanted |= new
        todo += new
    order = list(map(int, line.split()))
    return sorted(order) == sorted(wanted) and all(needs[b] <= set(order[:i]) for i, b in enumerate(order))


def valid_confused_set(given: str, line: str, case: int) -> bool:
    """Is there a choice of honest villagers and liars that explains every testimony?"""
    (n, _), *claims = [tuple(map(int, row.split())) for row in given.strip().split("\n")]

    def explained(confused) -> bool:
        return any(all(liar[a - 1] ^ liar[b - 1] ^ confused[a - 1] == c for a, b, c in claims)
                   for liar in itertools.product((0, 1), repeat=n))

    if line == "-1":
        return not any(map(explained, itertools.product((0, 1), repeat=n)))
    return len(line) == n and set(line) <= {"0", "1"} and explained(tuple(map(int, line)))


def valid_power(given: str, line: str, case: int) -> bool:
    """Is N the smallest exponent with A^N = 1 modulo M?"""
    n, (a, m) = int(given.split()[1 + case]), map(int, line.split())
    return pow(a, n, m) == 1 % m and not any(pow(a, k, m) == 1 % m for k in range(1, n))


VALID = {"livecodebench:abc315_e": valid_reading_order, "livecodebench:arc188_c": valid_confused_set,
         "livecodebench:arc191_c": valid_power}


def refused_outputs() -> list[dict]:
    """For each answer that failed with a wrong output: was the first output that differs a valid one?"""
    files = [DATA / "live" / f"code_grades_{CODE_VERSION}.jsonl",
             DATA / "live" / "parity" / f"code_cells_{CODE_VERSION}.jsonl"]
    records = [json.loads(line) for file in files for line in file.read_text().splitlines()]
    out = []
    for task, valid in VALID.items():
        inputs, seen = json.loads(load_sample(task)[0])["inputs"], Counter()
        for r in (r for r in records if r["task_id"] == task and not r["answer_id"].startswith("p3-")):
            found = REFUSED.search(r["error"] or "")
            if not (r["error"] or "").startswith("Wrong answer"):
                seen["other_failure"] += 1
            elif not found or len(inputs[r["tests_run"] - 1]) > 200:  # the message holds only part of a long output
                seen["too_long_to_check"] += 1
            else:
                good = valid(inputs[r["tests_run"] - 1], found.group(2).strip(), int(found.group(1)))
                seen["valid" if good else "not_valid"] += 1
        out.append({"task_id": task, "answers": sum(seen.values()),
                    **{k: seen[k] for k in ("valid", "not_valid", "too_long_to_check", "other_failure")}})
    return out


def passed_by_no_model(tables: dict) -> dict:
    scores, bank = tables["pilot_scores"], tables["pilot_bank"]
    code = scores[(scores["run"] == "p1") & (scores["family"] == "livecodebench")]
    passes = code.groupby("task_id")["quality"].sum() + bank.groupby("task_id")["quality"].sum()
    passes = passes.loc[code["task_id"].unique()]
    return {"tasks": sorted(passes.index[passes == 0]), "of": len(passes), "others": int((passes > 0).sum()),
            "passed_by_arm": code.groupby("arm")["quality"].sum().astype(int).to_dict()}


def main() -> None:
    run = Run(__file__)
    tables, manifest = load_tables(), load_manifest()
    code = manifest[manifest["family"] == "livecodebench"]
    split = code.set_index("task_id")["split"]
    with ProcessPoolExecutor(4) as pool:
        checked = [r for r in pool.map(malformed, code["task_id"], chunksize=4) if r]
    prompts = load_bank("tasks").set_index("task_id")["prompt"].loc[code["task_id"]]
    several = [t for t, prompt in prompts.items() if SEVERAL.search(prompt)]
    run.write("live/disputed_tasks", {
        "answer_keys": answer_keys(tables["pilot_scores"]),
        "coding_tests": {"tasks": len(code), "with_a_function_to_call": len(checked),
                         "malformed": [r | {"split": split[r["task_id"]]} for r in checked if r["malformed"]]},
        "says_any_answer_will_do": {s: [t for t in several if split[t] == s] for s in ("cal", "eval")},
        "passed_by_no_model": passed_by_no_model(tables), "refused_outputs": refused_outputs(),
    })


if __name__ == "__main__":
    main()
