"""Find tasks whose own text shows a fault in the benchmark.

Every rule here reads the task and nothing else: no answer, no score, and no answer key. So the list can be fixed
before the first evaluation answer exists, and no task can be dropped because of who failed it.
"""

from __future__ import annotations

import json
import re
from collections import Counter

ANY_ANSWER, ANY_ORDER, MALFORMED, DAMAGED, DUPLICATE, FROM_ANSWERS = (
    "any_answer", "any_order", "malformed_test", "damaged_option", "duplicate_option", "found_from_answers")
RULES = {
    ANY_ANSWER: "the statement says that any of several valid answers is accepted, and the grader compares with one",
    ANY_ORDER: "the same as any_answer in other words: a result in any order, or any value with a property",
    MALFORMED: "a test has an input of another shape than most tests of the task, so a right program crashes on it",
    DAMAGED: "an option reads as a clock time or a date, and most of the other options are numbers or quantities",
    DUPLICATE: "two options have the same text",
    FROM_ANSWERS: "found in Gate 2A by looking at answers, and no text rule catches it",
}

# Coding tasks

SEVERAL = re.compile(r"\bmultiple\b[^.\n]*\bany (?:one )?of them\b", re.I)  # Gate 2A's rule
OTHER_WORDS = re.compile(r"\b(?:return(?:ed)?|print(?:ed)?|output)\b[^.\n]*\bin any order\b|"
                         r"\b(?:return|print|output) any (?!of them\b)", re.I)


def accepts_several(statement: str) -> str | None:
    """The flag of a coding task whose statement takes any valid answer, or None."""
    if SEVERAL.search(statement):
        return ANY_ANSWER
    return ANY_ORDER if OTHER_WORDS.search(statement) else None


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


# Multiple-choice tasks

LETTERS = "ABCDEFGHIJ"
# What a spreadsheet makes of "10 pm" or "1/2": a clock time, or a date in one of the usual forms.
TIME = r"\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.?m\.?)?"
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
DATE = "|".join((rf"\d{{1,4}}[/-]\d{{1,2}}[/-]\d{{1,4}}(?:\s{TIME})?", rf"\d{{1,2}}[- ]{MONTH}(?:[- ,]+\d{{2,4}})?",
                 rf"{MONTH}[- .]+\d{{1,4}}(?:, \d{{4}})?"))
TIME_OR_DATE = re.compile(f"{TIME}|{DATE}", re.I)
# Short, and it starts with a number. No colon, because a ratio such as 1:16 looks like a time.
QUANTITY = re.compile(r"[-+~≈$£€¥(]*\d[^:]{0,24}")


def options(prompt: str) -> list[str]:
    """The options of the question at the end of the prompt. The worked examples before it are not read."""
    question = prompt[prompt.rfind("Question:"):]
    body = question[question.rfind("Options:\n") + len("Options:\n"):question.rfind("\nAnswer: Let's think")]
    out: list[str] = []
    for line in body.split("\n"):
        if len(out) < len(LETTERS) and line.startswith(f"{LETTERS[len(out)]}. "):
            out.append(line[3:])
        elif out:
            out[-1] += "\n" + line
        else:
            raise ValueError(f"no option A in {body[:80]!r}")
    return [" ".join(o.split()) for o in out]


def damaged_options(texts: list[str]) -> list[str]:
    """Options that read as a time or a date where most of the others are plain numbers or quantities."""
    odd = [bool(TIME_OR_DATE.fullmatch(t)) for t in texts]
    plain = [bool(QUANTITY.fullmatch(t)) and not o for t, o in zip(texts, odd, strict=True)]
    return [t for t, o in zip(texts, odd, strict=True) if o and 2 * sum(plain) > len(texts) - 1]


def duplicate_options(texts: list[str]) -> list[str]:
    return sorted(t for t, n in Counter(texts).items() if n > 1)
