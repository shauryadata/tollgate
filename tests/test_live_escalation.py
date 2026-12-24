"""Gate 2C, part C, on made-up answers: the bill of an escalation, its plans, the controls, and the guarantee."""

import numpy as np
import pandas as pd
import pytest

from tollgate.live import effort as F
from tollgate.live import escalation as X
from tollgate.live import routing as R
from tollgate.live.routing import Table

QUARTER, HALF = F.FRACTIONS.index(0.25), F.FRACTIONS.index(0.50)
MMLU = list(R.WORKLOADS).index("mmlu_pro")
RIGHT, COST = (0.70, 0.95), (1.0, 10.0)


def two_arms(n=3000, seed=0, signal=True):
    """A probe and one strong arm, the same in both families. With `signal`, one column says exactly whether the
    probe is right. Without, every task looks the same."""
    rng = np.random.default_rng(seed)
    Q = (rng.random((n, 2)) < RIGHT).astype(float)
    S = np.zeros((n, len(X.SIGNALS)))
    S[:, X.SIGNALS.index("parsed")] = Q[:, 0] if signal else 0.0
    family = np.where(np.arange(n) < 2 * n // 3, "mmlu_pro", "livecodebench")
    return Table((X.PROBE, "opus-xhigh"), 1, Q, np.tile(COST, (n, 1)), family, np.char.add(family, ":all")), S


def held_out(t, fit, family="mmlu_pro"):
    return t.rows(~fit & (t.family == family))


def five_arms(n_mmlu=400, n_code=200, seed=0):
    rng = np.random.default_rng(seed)
    family = np.array(["mmlu_pro"] * n_mmlu + ["livecodebench"] * n_code)
    kind = rng.integers(3, size=len(family))
    hard = rng.normal(size=(len(family), 1))
    strength = np.linspace(0.3, 1.6, 5) + rng.uniform(-0.3, 0.3, (2, 3, 5))
    Q = (0.8 * hard + 0.6 * rng.normal(size=(len(family), 5)) < strength[(family == "livecodebench") * 1, kind]) * 1.0
    C = np.array([1, 2, 6, 8, 20.0]) * np.exp(0.4 * hard + 0.2 * rng.normal(size=(len(family), 5))) / 1000
    S = np.c_[np.exp(0.7 * hard + 0.7 * rng.normal(size=(len(family), 1))), rng.random((len(family), 8))]
    names = ("haiku-med", "haiku-high", "sonnet-low", "sonnet-med", "opus-xhigh")
    return Table(names, 4, Q, C, family, np.char.add(family, np.char.mod(":%d", kind))), S


# The bill


def test_the_probe_is_paid_on_every_task_and_a_stronger_arm_on_top():
    t = Table(("haiku-med", "haiku-high", "opus-xhigh"), 2, np.ones((2, 3)), np.array([[1, 2, 10.0], [3, 4, 20.0]]),
              np.full(2, "mmlu_pro"), np.full(2, "mmlu_pro:x"))
    assert X.total(t, (0,)).tolist() == [[1, 3, 11], [3, 7, 23]]
    assert X.total(t, (0, 1)).tolist() == [[3, 3, 13], [7, 7, 27]]  # two probes: both paid, either answer kept
    assert X.total(t, ()).tolist() == t.C.tolist()
    assert X.added(t.C, (0,)).tolist() == [[0, 2, 10], [0, 4, 20]]


# The policy


def test_a_signal_that_says_when_the_probe_is_wrong_gives_the_gain_that_can_be_worked_out():
    t, S = two_arms()
    fit = R.split_masks(t.family)[0]
    found = X.primary(t.rows(fit), S[fit], t.rows(~fit), S[~fit], (0,))[MMLU]
    b = held_out(t, fit)
    p, q, wrong = b.Q[:, 0].mean(), b.Q[:, 1].mean(), 1 - b.Q[:, 0].mean()
    for i in (QUARTER, HALF):
        budget = F.FRACTIONS[i] * COST[1]
        escalated = min((budget - COST[0]) / COST[1], wrong)  # only tasks the probe got wrong, as the budget allows
        strong_there = b.Q[b.Q[:, 0] == 0, 1].mean()
        assert found[0, i] == pytest.approx(p + escalated * strong_there, abs=2e-3)
        assert found[2, i] == pytest.approx(p + (budget - COST[0]) / (COST[1] - COST[0]) * (q - p), abs=1e-9)
        assert found[0, i] - found[2, i] > 0.08
    # One category, so the category router is the best mix of the two arms, up to what it learned from other tasks.
    assert found[1, HALF] == pytest.approx(found[2, HALF], abs=0.01)


def test_signals_that_say_nothing_gain_nothing():
    t, S = two_arms(signal=False)
    fit = R.split_masks(t.family)[0]
    found = X.primary(t.rows(fit), S[fit], t.rows(~fit), S[~fit], (0,))[MMLU]
    b = held_out(t, fit)
    lift = b.Q[:, 1].mean() - b.Q[:, 0].mean()
    for i in (QUARTER, HALF):
        # It can only mix "keep all" with "escalate all", and an escalation costs the probe more than a direct call.
        spent = F.FRACTIONS[i] * COST[1] - COST[0]
        assert found[0, i] - found[2, i] == pytest.approx(spent * lift * (1 / COST[1] - 1 / (COST[1] - COST[0])))


def test_escalating_at_random_lands_on_the_line_between_the_two_arms():
    t, S = two_arms()
    fit = R.split_masks(t.family)[0]
    a, b, Sb = t.rows(fit), held_out(t, fit), S[~fit & (t.family == "mmlu_pro")]
    Qh, Ch = X.Logistic().fit(S[fit], a.family, a.category, a.Q, a.C).predict(Sb, b.family, b.category)
    points, chosen, single = X.plans(Qh, Ch, b, (0,), "mmlu_pro")
    random = X.random_points(chosen, b, (0,), "mmlu_pro")
    (c0, q0), (c1, q1) = (COST[0], b.Q[:, 0].mean()), (sum(COST), b.Q[:, 1].mean())
    assert random[:, 1] == pytest.approx(q0 + (random[:, 0] - c0) / (c1 - c0) * (q1 - q0))
    assert random[:, 0] == pytest.approx(points[:, 0])  # the same bill, other tasks
    assert single.tolist() == [[COST[0], q0], [COST[1], q1]]  # budgets are measured with the arms asked directly


def test_every_policy_and_control_is_scored_in_every_workload():
    t, S = five_arms()
    masks = R.split_masks(t.family)[:2]
    setup = X.Setup(t, S, masks, (0, 1), S2=np.c_[S, np.ones(len(S))])
    found = X.score_splits(setup, workers=1)
    names = {X.PRIMARY, *X.SECONDARY, *X.CONTROLS, "category"}
    assert all(set(f["policies"][w]) == names for f in found for w in R.WORKLOADS)
    one = found[0]["policies"]["pooled"]
    assert one["category"]["mix"] == one[X.PRIMARY]["mix"]  # one best mix for all of them: the arms asked directly
    fit = masks[0]
    again = X.primary(t.rows(fit), S[fit], t.rows(~fit), S[~fit], setup.probes())
    here = [[one[n][k] for n, k in ((X.PRIMARY, "router"), ("category", "router"), (X.PRIMARY, "mix"))]]
    assert np.allclose(np.array(here, float)[0], again[0], equal_nan=True)
    assert set(found[0]["fixed_price"]["pooled"]) == {"escalation", "category_probe", "category"}
    assert set(found[0]["prediction"]) == {X.PRIMARY, "category_probe"}
    rows = found[0]["prediction"][X.PRIMARY]["mmlu_pro"]
    assert rows["reliability"].shape == (3, X.BINS) and rows["reliability"][0].sum() == (~fit & (
        t.family == "mmlu_pro")).sum()
    assert [r["option"] for r in rows["options"]] == list(t.names)


def test_shuffled_signals_stay_inside_their_family():
    t, S = five_arms()
    out = X.shuffled(S, t.family, np.random.default_rng(0))
    for f in ("mmlu_pro", "livecodebench"):
        r = t.family == f
        assert sorted(out[r, 0]) == sorted(S[r, 0]) and not np.array_equal(out[r, 0], S[r, 0])


def test_a_resample_is_fixed_by_its_number_and_keeps_the_shape():
    t, S = five_arms(200, 100)
    pipeline = X.Resamples(t, S)
    one = pipeline.once(3)
    assert one.shape == (3, 3, len(F.FRACTIONS)) and np.array_equal(one, pipeline.once(3), equal_nan=True)
    assert not np.array_equal(one, pipeline.once(4), equal_nan=True)
    assert np.array_equal(X.bootstrap(pipeline, 2, workers=1)[1], pipeline.once(1), equal_nan=True)


# The predictors


def test_the_design_is_fixed_by_the_fitted_tasks():
    S = np.array([[1.0, 5.0, 0.0], [3.0, 5.0, 1.0]])
    design = X.Design.fit(S, np.array(["a", "b"]))
    assert design.used.tolist() == [True, False, True]  # a signal that never varies is left out
    out = design(np.array([[2.0, 9.0, 0.5]]), np.array(["never seen"]))
    assert out.tolist() == [[0.0, 0.0, 0.0, 0.0]]  # at the fitted mean, and in no known category


def test_an_arm_that_is_always_right_needs_no_model_and_cost_guesses_are_right_on_average():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(500, 2))
    assert X.guess_right(X.fit_right(x, np.ones(500)), x[:3]).tolist() == [1.0] * 3
    cost = np.exp(0.5 * x[:, 0] + rng.normal(0, 0.8, 500))
    model = X.fit_cost(x, cost)
    assert X.guess_cost(model, x).mean() == pytest.approx(cost.mean(), rel=0.05)
    assert np.exp(model[0].predict(x)).mean() < 0.8 * cost.mean()  # without the factor the guess is far too low


@pytest.mark.parametrize("predictor", list(X.PREDICTORS.values()))
def test_every_predictor_guesses_a_chance_and_a_cost_per_task_and_option(predictor):
    t, S = five_arms()
    fit = R.split_masks(t.family)[0]
    a, b = t.rows(fit), t.rows(~fit)
    Qh, Ch = predictor().fit(S[fit], a.family, a.category, a.Q, a.C).predict(S[~fit], b.family, b.category)
    assert Qh.shape == Ch.shape == b.Q.shape and (Qh >= 0).all() and (Qh <= 1).all() and (Ch > 0).all()
    assert Ch.mean(0) == pytest.approx(b.C.mean(0), rel=0.25)
    # Harder tasks show a longer thinking length here, so the guess for the probe must fall with it.
    assert np.corrcoef(Qh[:, 0], S[~fit, 0])[0, 1] < -0.1


# The guarantee


def test_the_exact_bound():
    assert X.upper_bound(0, 59, 0.95) == pytest.approx(1 - 0.05 ** (1 / 59))
    assert X.upper_bound(0, 59, 0.95) < 0.05 < X.upper_bound(0, 58, 0.95)  # 59 right in a row are needed for 5%
    assert X.upper_bound(3, 3, 0.95) == 1.0 and X.upper_bound(5, 100, 0.95) > 0.05
    # At the 99.5% of one size among ten: what the walkthrough says about how little can pass.
    level = 1 - (1 - X.CONFIDENCE) / X.SIZES
    assert level == pytest.approx(0.995) and X.upper_bound(0, 100, level) > 0.05
    assert X.upper_bound(0, 104, level) < 0.05 < X.upper_bound(0, 103, level)
    assert X.upper_bound(0, 145, level) < 0.05 < X.upper_bound(1, 145, level)
    assert X.upper_bound(16, 600, level) < 0.05 < X.upper_bound(17, 600, level)


def test_the_guarantee_keeps_what_it_can_stand_for_and_nothing_else():
    t, S = two_arms(4000)
    fit = R.split_masks(t.family)[0]
    found = X.guarantee(S[fit], t.rows(fit), S[~fit], t.rows(~fit), 0, np.random.default_rng(0))["mmlu_pro"]
    assert found["kept"] == pytest.approx(RIGHT[0], abs=0.04) and found["wrong_among_kept"] == 0 and found["held"]
    t, S = two_arms(4000, signal=False)  # nothing tells the probe's right answers from its wrong ones
    found = X.guarantee(S[fit], t.rows(fit), S[~fit], t.rows(~fit), 0, np.random.default_rng(0))["mmlu_pro"]
    assert found["threshold"] is None and found["kept"] == 0 and found["held"]


# Signals from the committed rows


@pytest.fixture
def rows():
    answers = pd.DataFrame({
        "task_id": ["m:1", "c:1", "c:2", "m:1", "c:1", "c:2"], "family": ["mmlu_pro", "livecodebench"] * 3,
        "arm": ["haiku-med"] * 3 + ["haiku-high"] * 3, "sample_index": 0,
        "thinking_tokens": [0, 99, 9, 50, 99, 9], "output_tokens": [9, 199, 19, 60, 199, 19], "input_tokens": 99,
        "stop_reason": ["end_turn", "end_turn", "max_tokens", "end_turn", "end_turn", "end_turn"],
        "parse_ok": [True, True, False, True, True, True], "parsed_answer": ["B", None, None, "C", None, None]})
    answers["family"] = ["mmlu_pro", "livecodebench", "livecodebench"] * 2
    public = pd.DataFrame({"task_id": ["c:1", "c:2", "c:1", "c:2"], "arm": ["haiku-med"] * 2 + ["haiku-high"] * 2,
                           "sample_index": 0, "all_passed": [True, False, True, False],
                           "share_passed": [1.0, 0.0, 1.0, 0.5], "timed_out": [False, False, False, True],
                           "tests_passed": [3, 0, 3, 1]})
    return answers, public


def test_signals_come_from_the_answer_and_the_public_tests_only(rows):
    answers, public = rows
    S = X.signals(answers, public, np.array(["c:2", "m:1", "c:1"]))
    assert S.shape == (3, len(X.SIGNALS))
    assert S[:, :3] == pytest.approx(np.log([[10, 20, 100], [1, 10, 100], [100, 200, 100]]))
    assert S[:, 3:].tolist() == [[1, 1, 0, 0, 0, 0], [0, 0, 1, 0, 0, 0], [1, 0, 1, 1, 1, 0]]
    with pytest.raises(ValueError, match="no public-test row"):
        X.signals(answers, public[public["task_id"] != "c:2"], np.array(["c:2", "m:1", "c:1"]))
    refused = answers.astype({"thinking_tokens": float})
    refused.loc[0, ["thinking_tokens", "stop_reason", "parse_ok"]] = [np.nan, "refusal", False]
    assert X.signals(refused, public, np.array(["m:1"]))[0, [0, 3, 5]].tolist() == [0, 0, 0]  # no count is no thinking


def test_two_answers_agree_without_a_grade(rows):
    answers, public = rows
    tasks = np.array(["m:1", "c:1", "c:2"])
    assert X.agreement(answers, public, tasks).tolist() == [0, 1, 0]  # B against C, 3 and 3 tests, 0 and 1 tests
    same = answers.assign(parsed_answer=["B", None, None] * 2)
    assert X.agreement(same, public, tasks).tolist() == [1, 1, 0]


# Tables that fit nothing


def test_no_policy_can_beat_the_oracle_and_paying_the_probe_never_helps_it():
    t, _ = five_arms()
    again, _ = five_arms(seed=1)
    again = Table(t.names, t.ref, again.Q, again.C, t.family, t.category)
    found = {(r["workload"], r["oracle"], r["scored_on"], r["budget"]): r for r in X.ceiling(t, again)}
    for w in R.WORKLOADS:
        for b in F.FRACTIONS[1:]:
            direct, paid = found[w, "direct", "first", b], found[w, "escalation", "first", b]
            assert direct["gain"] > 0 and (paid["quality"] is None or paid["quality"] <= direct["quality"] + 1e-12)
            assert found[w, "direct", "second", b]["quality"] < direct["quality"]  # it knew the first answers only


def test_the_tenths_of_thinking_length_hold_every_task_once():
    t, S = five_arms()
    found = pd.DataFrame(X.by_thinking(t, S[:, 0]))
    assert len(found) == 2 * X.TENTHS * 5
    probe = found[found["arm"] == X.PROBE]
    assert probe.groupby("family")["tasks"].sum().to_dict() == {"livecodebench": 200, "mmlu_pro": 400}
    assert probe["points_per_dollar"].isna().all() and (probe["gain_over_probe"] == 0).all()
    one = found[(found["family"] == "mmlu_pro") & (found["arm"] == "opus-xhigh")]
    assert (one["cost_against_own_mean"] * one["tasks"]).sum() / 400 == pytest.approx(1)
    assert one["thinking_from"].is_monotonic_increasing
    assert one["cost_against_own_mean"].iloc[-1] > one["cost_against_own_mean"].iloc[0]  # harder tasks cost more


def test_asked_twice_counts_where_the_two_answers_differ():
    t, _ = two_arms(150)
    t = t.rows(t.family == "mmlu_pro")
    second = Table(t.names, t.ref, 1 - t.Q, t.C, t.family, t.category)
    differ = np.arange(100) < 20
    found = {r["answers"]: r for r in X.asked_twice(t, second, differ)}
    assert found["differ"]["tasks"] == 20 and found["agree"]["share_of_tasks"] == 0.8
    assert found["differ"]["first_right"] == pytest.approx(t.Q[:20, 0].mean())
    assert found["differ"]["second_right"] == pytest.approx(1 - t.Q[:20, 0].mean())
    assert found["differ"]["arms_right"]["opus-xhigh"] == pytest.approx(t.Q[:20, 1].mean())


def test_the_category_router_in_a_resample_is_the_one_of_gate_2bs_interval():
    t, S = five_arms(200, 100)
    menus = {"five": (t.names, "opus-xhigh")}
    asked = tuple(R.Question("five", "category", w) for w in R.WORKLOADS)
    theirs = R.Pipeline(t, menus, asked, X.Resamples(t, S).seed, fractions=F.FRACTIONS).once(5)
    mine = X.Resamples(t, S).once(5)
    assert np.allclose(mine[:, 1], theirs[:, 0], equal_nan=True)  # the category router's quality
    assert np.allclose(mine[:, 2], theirs[:, 1], equal_nan=True)  # the best mix
