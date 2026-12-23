"""Did the probe of the new prompt pass? Writes results/live/probe_check.json.

The rule was fixed in the gate prompt before the probe was sent: no request is refused, and the frozen grader reads a
letter in at least 9 of the 10 multiple-choice answers of every arm. Quality plays no part, so none is shown.
Run it after `python -m tollgate.live grade`.
"""

from tollgate.live import tables
from tollgate.live.config import load_config
from tollgate.live.store import Store
from tollgate.results import Run

PROBE, LETTERS_NEEDED = "cprobe", 9


def main() -> None:
    run, config = Run(__file__), load_config()
    store = Store(config.caps["gate"])
    asked = tables.read(store, "requests")
    t = asked[asked["run"] == PROBE].merge(tables.read(store, "responses"), on="request_id", validate="one_to_one")
    t = t.merge(tables.read(store, "grades"), on="request_id", validate="one_to_one")
    rows = [{"arm": arm, "family": family, "prompt": g["prompt"].iloc[0], "answers": len(g),
             "refused": int((g["outcome"] == "refused").sum()), "cut_off": int((g["outcome"] == "truncated").sum()),
             "readable": int(g["parse_ok"].sum()), "thinking_tokens_mean": float(g["thinking_tokens"].mean()),
             "visible_tokens_mean": float((g["output_tokens"] - g["thinking_tokens"]).mean()),
             "longest_visible_answer_chars": int(g["text_chars"].max()),
             "billed_usd": float(g["billed_cost_usd"].sum())}
            for (family, arm), g in sorted(t.groupby(["family", "arm"]), key=lambda x: (
                x[0][0] != "mmlu_pro", list(config.arms).index(x[0][1])))]
    wanted = {(a, f): n for f, n in config.runs[PROBE].tasks.items() for a in config.runs[PROBE].only.get(
        f, config.runs[PROBE].arms)}
    checks = {
        "every_request_was_answered": {(r["arm"], r["family"]): r["answers"] for r in rows} == wanted,
        "no_request_was_refused": not any(r["refused"] for r in rows),
        "the_grader_reads_a_letter_in_9_of_10": all(r["readable"] >= LETTERS_NEEDED for r in rows
                                                    if r["family"] == "mmlu_pro")}
    run.write("live/probe_check", {"passed": all(checks.values()), "checks": checks, "arms": rows})
    for r in rows:
        print(f"{r['arm']:11s} {r['family']:14s} {r['answers']} answers, {r['refused']} refused, {r['readable']} "
              f"readable, {r['thinking_tokens_mean']:.0f} thinking and {r['visible_tokens_mean']:.0f} visible tokens, "
              f"longest text {r['longest_visible_answer_chars']} characters, ${r['billed_usd']:.4f}")
    print(checks)
    if not all(checks.values()):
        raise SystemExit("the probe did not pass: stop and report")


if __name__ == "__main__":
    main()
