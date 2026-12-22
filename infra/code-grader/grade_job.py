"""Runs inside the grading container. Grades every answer to one task with LiveCodeBench's own code.

Reads /job/input.json and writes /job/output.json. The job folder is the only thing mounted, and the output
file, which already exists, is the only thing in it that can be written.
"""

import json
import os
import time

JOB = "/job"


def main():
    with open(f"{JOB}/input.json") as f:
        job = json.load(f)
    # Solutions may print without end. Nothing they print is needed, because the evaluator captures its own copy.
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)
    os.dup2(quiet, 2)

    from lcb_runner.evaluation.compute_code_generation_metrics import codegen_metrics
    from lcb_runner.lm_styles import LMStyle
    from lcb_runner.utils.extraction_utils import extract_code

    codes = [extract_code(a["text"], LMStyle.OpenAIChat) for a in job["answers"]]
    start = time.perf_counter()
    _, results, metadata = codegen_metrics(
        [{"input_output": job["input_output"]}], [codes], num_process_evaluate=job["processes"],
        timeout=job["timeout_seconds"],
    )
    seconds = time.perf_counter() - start
    graded = []
    for answer, code, tests, meta in zip(job["answers"], codes, results[0], map(json.loads, metadata[0]), strict=True):
        graded.append({
            "answer_id": answer["answer_id"], "passed": all(t > 0 for t in tests), "tests_run": len(tests),
            "code_chars": len(code), "error_code": meta.get("error_code"),
            "error": str(meta.get("error") or meta.get("error_message") or "")[:200],
            "solution_seconds": meta.get("execution time"),
        })
    with open(f"{JOB}/output.json", "w") as f:
        json.dump({"seconds": seconds, "graded": graded}, f)


if __name__ == "__main__":
    main()
