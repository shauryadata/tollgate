"""The two extras of Gate 2B, on made-up data with known answers."""

import importlib.util
import sys

import numpy as np
import pandas as pd
import pytest

from tollgate.live.routing import Table
from tollgate.optim import dual
from tollgate.optim.problem import RoutingProblem
from tollgate.paths import ROOT

spec = importlib.util.spec_from_file_location("stretch", ROOT / "experiments" / "live" / "stretch.py")
S = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = S  # a dataclass in the module needs it there while its class body runs
spec.loader.exec_module(S)


def made_up(n=600, seed=1):
    """Two arms. The word in the question decides whether the cheap arm is right. The category does not."""
    rng = np.random.default_rng(seed)
    family = np.array(["mmlu_pro"] * n + ["livecodebench"] * n)
    category = np.array([f"mmlu_pro:{'ab'[i % 2]}" for i in range(n)] + ["livecodebench:easy"] * n)
    easy = rng.random(2 * n) < 0.5
    Q = np.c_[easy.astype(float), np.ones(2 * n)]
    C = np.tile([0.1, 1.0], (2 * n, 1))
    texts = [("apple pie " if e else "quantum field ") + " ".join(rng.choice(list("abcdefgh"), 5)) for e in easy]
    return Table(("cheap", "dear"), 1, Q, C, family, category), texts


def test_a_router_that_reads_finds_what_the_category_hides():
    t, texts = made_up()
    rows = {(r["router"], r["budget"]): r for r in S.text_routers(t, texts, workers=1)}
    # Half of the tasks need the dear arm. A mix buys 4/9 of them at half the dear arm's cost, the reader 8/9.
    assert rows["text", 0.5]["gain"]["mean"] == pytest.approx(0.5 * 4 / 9, abs=0.03)
    assert abs(rows["category", 0.5]["gain"]["mean"]) < 0.03
    assert rows["text", 0.5]["over_category"]["mean"] == pytest.approx(0.5 * 4 / 9, abs=0.03)
    assert rows["category", 0.25]["over_category"]["mean"] == 0


def test_only_the_question_is_left_of_a_prompt():
    example = "\n\nQuestion:\nold\nOptions:\nA. 1\nAnswer: Let's think step by step. The answer is (A)."
    asked = ["Question:\nnew one\nOptions:\nA. x", "Question:\nis this a Question: yes\nOptions:\nA. y"]
    prompts = [*(f"Think.{example}\n\n{q}\nAnswer: Let's think step by step." for q in asked),
               "Solve it.\nPrint a sum.", "Solve it.\nPrint a list."]
    family = np.array(["mmlu_pro", "mmlu_pro", "livecodebench", "livecodebench"])
    assert S.questions_alone(prompts, family) == [*asked, "Print a sum.", "Print a list."]


def test_speeds_come_back_from_answers_made_with_them():
    think, words = np.array([0, 0, 0, 300, 600]), np.array([100, 200, 400, 100, 200])
    total = 0.5 + (think + words) / 200
    probe = pd.DataFrame({"arm": "a", "thinking_tokens": think, "output_tokens": think + words,
                          "total_seconds": total, "first_text_seconds": 0.5 + think / 200})
    s = S.speeds(probe, {"a": "model"}).loc["model"]
    assert s["start_seconds"] == pytest.approx(0.5) and s["tokens_per_second"] == pytest.approx(200)
    assert s["median_error"] == pytest.approx(0, abs=1e-12)


def test_without_a_time_cap_the_plan_is_the_dual_rules_and_a_cap_only_costs_quality():
    rng = np.random.default_rng(3)
    Q, C, T = rng.random((7, 4)), rng.random((7, 4)) + 0.1, rng.random((7, 4)) + 0.1
    w = rng.dirichlet(np.ones(7))
    budget = float((C.min(1) * w).sum() * 1.4)
    free = S.best_plan(Q, C, T, w, budget, None)
    value = lambda M, x: float((M * x * w[:, None]).sum())  # noqa: E731
    same = dual.solve(RoutingProblem(Q * w[:, None] * 7, C * w[:, None] * 7, budget, reference=0)).x
    assert value(Q, free) == pytest.approx(value(Q, same), abs=1e-9)
    slower = value(T, free)
    assert value(Q, S.best_plan(Q, C, T, w, budget, slower * 1.01)) == pytest.approx(value(Q, free), abs=1e-9)
    tight = S.best_plan(Q, C, T, w, budget, slower * 0.8)
    assert value(T, tight) <= slower * 0.8 + 1e-9 and value(Q, tight) < value(Q, free)
    assert S.best_plan(Q, C, T, w, budget, float((T.min(1) * w).sum()) * 0.9) is None


def test_the_latency_frontier_reports_what_was_delivered():
    t, _ = made_up()
    T = np.tile([1.0, 3.0], (len(t.Q), 1))
    rows = {(r["budget"], r["time_cap_share"]): r for r in S.latency_frontier(t, T, (None, 0.5))}
    assert rows[1.0, None]["quality"] == pytest.approx(1.0) and rows[1.0, None]["seconds"] == pytest.approx(3.0)
    assert rows[1.0, 0.5]["seconds"] == pytest.approx(1.5) and rows[1.0, 0.5]["quality"] < 1
    assert not rows[0.05, None]["feasible"]
