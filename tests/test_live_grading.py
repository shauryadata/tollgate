"""The multiple-choice grader. Its agreement with the bank's own scores is in results/live/grader_parity.json."""

import pytest

from tollgate.live.grading import grade_choice, read_letter


@pytest.mark.parametrize("text, letter", [
    ("So the answer is (C).", "C"),
    ("The answer is C", "C"),
    ("THE ANSWER IS (c)!", "C"),
    ("the answer is (A). Wait, no. The answer is (B).", "B"),  # the last one counts
    ("The correct answer is (D) Polysaccharides.", "D"),
    ("The answer is\n(E)", "E"),
    ("The answer is (F", "F"),
    ("The answer is G)", "G"),
    ("the answer is (A). The answer is (K).", "A"),  # K is not an option here
    ("The answer is a decrease of 5%", None),  # an article, not option A
    ("The answer is Beta decay", None),
    ("The answer is (none of the above).", None),
    ("The answer is **(J)**.", None),  # the bank scores this 0 as well
    ("I would pick (B).", None),
    ("", None),
    (None, None),
])
def test_read_letter(text, letter):
    assert read_letter(text, "ABCDEFGHIJ") == letter


def test_nothing_readable_is_zero_and_flagged_never_a_guess():
    for text in ("I am not sure.", "", None):
        grade = grade_choice(text, "end_turn", "A", "ABCD")
        assert (grade.quality, grade.parse_ok, grade.parsed_answer, grade.outcome) == (0, False, None, "unparsed")


def test_right_and_wrong():
    assert grade_choice("The answer is (B).", "end_turn", "B", "ABCD").quality == 1
    wrong = grade_choice("The answer is (C).", "end_turn", "B", "ABCD")
    assert (wrong.quality, wrong.parse_ok, wrong.outcome) == (0, True, "wrong")


@pytest.mark.parametrize("stop_reason, outcome", [("max_tokens", "truncated"), ("refusal", "refused"),
                                                  ("model_context_window_exceeded", "truncated")])
def test_an_unfinished_answer_scores_zero_even_if_its_text_is_right(stop_reason, outcome):
    grade = grade_choice("The answer is (B). Let me check again", stop_reason, "B", "ABCD")
    assert (grade.quality, grade.parsed_answer, grade.outcome) == (0, "B", outcome)
