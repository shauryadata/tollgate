"""Every section of docs/live/NUMBERS.md, in the order of the page, and what the warehouse does with it.

A section either names the parity check that rebuilds its plain columns from the marts, or the reason why it is
not a plain count, mean, or sum. A test fails if the page has a section that is not here, so no table of a report
is left out without a word. In a mixed table the plain columns are rebuilt and the others are not.
"""

HELD_OUT = ("It comes from tasks that were held out, from a router, or from a fitted model. Such a number is a "
            "gain or a saving, and no mart reports one.")
SHADOW = "It is a price from a linear program."
PROJECTION = "It is a projection or a rule about money or sample size, made before the answers existed."
QUANTILE = "It is a median or another quantile, or it bins tasks by one."
NOT_IN_GIT = "It is about single tasks and their text, or it is read from the store that is not in git."
FLAGS = "It holds yes and no of checks, and no count of answers."

SECTIONS = (
    ("Graders", "P19"),
    ("Pilot, LiveCodeBench", "P13"),
    ("Pilot, MMLU-Pro", "P13"),
    ("Every arm on only the tasks that `opus-med` answered", "P13"),
    ("Run-to-run noise: the same MMLU-Pro tasks asked twice", "P09"),
    ("Mistakes that the arms share", "P22"),
    ("Tasks where the benchmark is wrong", NOT_IN_GIT),
    ("Latency", QUANTILE),
    ("The bank's five models on the same tasks", "P18"),
    ("The judge check", "P20"),
    ("Spend", "P11"),
    ("Projected bill of Part B", PROJECTION),
    ("How precisely each sample size separates two arms", PROJECTION),
    ("Recommended plan for Part B", PROJECTION),
    ("The headline", HELD_OUT),
    ("Spend of Gate 2B", "P11"),
    ("The stop rule on cost", PROJECTION),
    ("Checks of the run and of the analysis", FLAGS),
    ("Our graders on the bank's answers to every task in use", "P19"),
    ("Refused answers, by prompt", "P10"),
    ("Refused in block 1 by subject, the bank's MMLU-Pro prompt", "P10"),
    ("Refused since the new prompt, task by task", NOT_IN_GIT),
    ("The same calibration questions under both prompts: the bank's to ours", "P15"),
    ("The two arms that left the menu", "P10"),
    ("Refused coding answers, with and without thinking", "P10"),
    ("Calibration tasks, all five arms", "P14"),
    ("Single arms, Pooled", "P03"),
    ("Single arms, MMLU-Pro", "P03"),
    ("Single arms, LiveCodeBench", "P03"),
    ("The bank's five models on the same tasks", "P18"),
    ("Five Claude arms, 60 splits", HELD_OUT),
    ("Five Claude arms, cold start", HELD_OUT),
    ("One arm per Claude model, 60 splits", HELD_OUT),
    ("The bank's five models, 60 splits", HELD_OUT),
    ("All ten, 60 splits", HELD_OUT),
    ("One arm per Claude model, cold start", HELD_OUT),
    ("The bank's five models, cold start", HELD_OUT),
    ("All ten, cold start", HELD_OUT),
    ("Gain of the category router on every menu, points, 60 splits", HELD_OUT),
    ("Five arms against one arm per model, at equal budget, points", HELD_OUT),
    ("More effort inside one model, on the same tasks", "P16"),
    ("Run-to-run noise", "P09"),
    ("The oracle on one sample and on two, Pooled", HELD_OUT),
    ("The oracle on one sample and on two, MMLU-Pro", HELD_OUT),
    ("The oracle on one sample and on two, LiveCodeBench", HELD_OUT),
    ("Gain by the number of graded tasks, pooled, points", HELD_OUT),
    ("Half the width of the headline's interval, by the number of MMLU-Pro tasks", PROJECTION),
    ("Planned against delivered quality, Pooled", HELD_OUT),
    ("Planned against delivered quality, MMLU-Pro", HELD_OUT),
    ("Planned against delivered quality, LiveCodeBench", HELD_OUT),
    ("Quality by category, and where the category router sends each one", "P05"),
    ("List cost per task by category", "P05"),
    ("The bank's models at 50% of `deepseek-v4-pro`'s cost, gain in points", HELD_OUT),
    ("Sensitivity of the gain, category router, points", HELD_OUT),
    ("What the token limit took", "P17"),
    ("The shadow price of the budget, category router", SHADOW),
    ("The three numbers", HELD_OUT),
    ("Seven arms on the same tasks, Pooled", "P04"),
    ("Seven arms on the same tasks, MMLU-Pro", "P04"),
    ("Seven arms on the same tasks, LiveCodeBench", "P04"),
    ("Each new arm against `opus-xhigh` on the same tasks", "P06"),
    ("Every effort step of every model", "P06"),
    ("The shadow price of the budget, category router, the five arms of Gate 2B", SHADOW),
    ("The shadow price of the budget, category router, the wide menu", SHADOW),
    ("What the new arms add at equal budget: `wide` minus `claude5`, points", HELD_OUT),
    ("Routers against the best mix, the wide menu, 60 splits", HELD_OUT),
    ("Routers against the best mix, the five arms of Gate 2B, 60 splits", HELD_OUT),
    ("Quality by category on the wide menu, and where the category router sends each one", "P05"),
    ("Planned against delivered quality, category router, wide menu", HELD_OUT),
    ("The oracle on one sample and on two, pooled, the wide menu", HELD_OUT),
    ("The oracle on one sample and on two, pooled, the five arms of Gate 2B", HELD_OUT),
    ("Run-to-run noise of the new arms: the same tasks asked twice", "P09"),
    ("The new arms on the calibration tasks", "P14"),
    ("Refused and cut-off answers of the new arms, by run", "P10"),
    ("The money rule after the calibration", PROJECTION),
    ("The money rule after block 1 of the main run", PROJECTION),
    ("Spend of Gate 2C", "P11"),
    ("The saving at equal quality, the five arms of Gate 2B", HELD_OUT),
    ("The saving at equal quality, the wide menu", HELD_OUT),
    ("The public tests on the probes' code", "P21"),
    ("Every policy minus the category router, points, Pooled, the five arms of Gate 2B", HELD_OUT),
    ("The escalation router at every budget, the five arms of Gate 2B", HELD_OUT),
    ("Every policy minus the category router, points, MMLU-Pro, the five arms of Gate 2B", HELD_OUT),
    ("Every policy minus the category router, points, LiveCodeBench, the five arms of Gate 2B", HELD_OUT),
    ("One price set on the fitted side: quality, and what was spent, the five arms of Gate 2B", HELD_OUT),
    ("How good the guesses are on held-out tasks, the five arms of Gate 2B", HELD_OUT),
    ("Reliability of \"the probe is right\", logistic regression", HELD_OUT),
    ("Keeping the probe's answer with at most 5% wrong, at 95% confidence, the five arms of Gate 2B", HELD_OUT),
    ("The escalation router minus the category router by the share of tasks fitted, pooled, the five arms of Gate 2B",
     HELD_OUT),
    ("The policy scored on second answers, minus the category router on the same answers, the five arms of Gate 2B",
     HELD_OUT),
    ("The ceiling: an oracle on first answers, scored on second answers, pooled, the five arms of Gate 2B", HELD_OUT),
    ("Tasks by the probe's thinking length, MMLU-Pro", QUANTILE),
    ("Tasks by the probe's thinking length, LiveCodeBench", QUANTILE),
    ("Asking the probe twice: when its two answers differ", "P23"),
    ("Every policy minus the category router, points, Pooled, the wide menu", HELD_OUT),
    ("The escalation router at every budget, the wide menu", HELD_OUT),
    ("Every policy minus the category router, points, MMLU-Pro, the wide menu", HELD_OUT),
    ("Every policy minus the category router, points, LiveCodeBench, the wide menu", HELD_OUT),
    ("One price set on the fitted side: quality, and what was spent, the wide menu", HELD_OUT),
    ("How good the guesses are on held-out tasks, the wide menu", HELD_OUT),
    ("Keeping the probe's answer with at most 5% wrong, at 95% confidence, the wide menu", HELD_OUT),
    ("The escalation router minus the category router by the share of tasks fitted, pooled, the wide menu", HELD_OUT),
    ("The policy scored on second answers, minus the category router on the same answers, the wide menu", HELD_OUT),
    ("The ceiling: an oracle on first answers, scored on second answers, pooled, the wide menu", HELD_OUT),
    ("Checks of the run and of the analysis", FLAGS),
)

QUANTILES_LEFT_OUT = "Counts, shares and means are rebuilt. Medians and 95th percentiles are quantiles and are not."
ROUTER_LEFT_OUT = "Quality and cost by category are rebuilt. Where the router sends a category comes from fitted tasks."
BOOTSTRAP_LEFT_OUT = "The difference, the counts and the costs are rebuilt. The interval is a bootstrap and is not."

# A table with columns of both kinds. The check rebuilds the plain ones, and this says what it leaves out and why.
PARTLY = {
    "Graders": "Only the number of graded multiple-choice answers and of their tasks is rebuilt. The agreement of "
               "the grader as it is, without the cut-off rule, needs its grade of the cut-off answers, and no "
               "committed file holds that. The coding rows are on the 388 tasks of Gate 2A, and no committed file "
               "names them. The seconds and the size of the image are no counts of answers.",
    "Our graders on the bank's answers to every task in use":
        "Answers graded, cut-off answers, those of them that the bank scored 1, and the same score with the cut-off "
        "rule are rebuilt. The three rows of the grader without the cut-off rule need its grade of the cut-off "
        "answers, and no committed file holds that.",
    "Pilot, LiveCodeBench": QUANTILES_LEFT_OUT,
    "Pilot, MMLU-Pro": QUANTILES_LEFT_OUT,
    "Every arm on only the tasks that `opus-med` answered": QUANTILES_LEFT_OUT,
    "Calibration tasks, all five arms": QUANTILES_LEFT_OUT,
    "The new arms on the calibration tasks": QUANTILES_LEFT_OUT,
    "Quality by category, and where the category router sends each one": ROUTER_LEFT_OUT,
    "Quality by category on the wide menu, and where the category router sends each one": ROUTER_LEFT_OUT,
    "Each new arm against `opus-xhigh` on the same tasks": BOOTSTRAP_LEFT_OUT,
    "Every effort step of every model": BOOTSTRAP_LEFT_OUT,
}

# A check with no section on the page, and what it stands for.
NO_SECTION = {
    "P01": "A check of the warehouse itself: the fact holds every row of the three score files.",
    "P02": "A check of the warehouse itself: the dimensions hold the task list and the config.",
    "P07": "The best mix on all tasks. The reports draw it on held-out tasks, so the page has no table of it.",
    "P08": "How often two arms are right on the same task. The reports have no table of it.",
    "P12": "The category plan on all tasks, in sample. The reports show it only beside the quality by category.",
}
