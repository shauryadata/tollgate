"""Turn a model's answer into a score. This file holds the multiple-choice grader and what both graders share.

The rule is the one the task's own prompt sets: "finish your answer with "the answer is (X)"". The last such
statement counts. If there is none, the score is 0 and `parse_ok` is false. It never guesses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MCQ_GRADER, MCQ_VERSION = "mcq", "1"
CUT_OFF = {"max_tokens", "model_context_window_exceeded"}

# The phrase may be in any case and the parentheses are optional. A bare letter must be a capital, because
# "the answer is a decrease" does not choose option A.
ANSWER = re.compile(r"(?i:answer is)\s*(?:\(([A-Za-z])\)|\(?([A-Z])\)?(?![A-Za-z]))")


@dataclass(frozen=True)
class Grade:
    quality: int
    parse_ok: bool
    parsed_answer: str | None
    outcome: str


def read_letter(text: str | None, labels: str) -> str | None:
    """The last stated answer that is one of the options, or None."""
    letters = [(m.group(1) or m.group(2)).upper() for m in ANSWER.finditer(text or "")]
    return next((x for x in reversed(letters) if x in labels), None)


def grade_choice(text: str | None, stop_reason: str | None, key: str, labels: str) -> Grade:
    letter = read_letter(text, labels)
    unfinished = unfinished_outcome(stop_reason)
    if unfinished:
        return Grade(0, letter is not None, letter, unfinished)
    if letter is None:
        return Grade(0, False, None, "unparsed")
    return Grade(int(letter == key), True, letter, "correct" if letter == key else "wrong")


def unfinished_outcome(stop_reason: str | None) -> str | None:
    """A cut-off or refused answer scores 0 whatever its text says. None means the answer ended normally."""
    if stop_reason in CUT_OFF:
        return "truncated"
    return "refused" if stop_reason == "refusal" else None
