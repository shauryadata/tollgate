"""The committed live results: do they follow from the committed tables, and do the pages follow from them?"""

import importlib.util
import json

import pandas as pd
import pytest

from tollgate.live.bank import load_manifest
from tollgate.live.build import run_specs
from tollgate.live.config import LIVE_RESULTS, load_config
from tollgate.live.report import load_tables
from tollgate.paths import FIGURES, ROOT
from tollgate.results import clean

LIVE = ROOT / "experiments" / "live"


def module(name):
    spec = importlib.util.spec_from_file_location(name, LIVE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stored(name):
    file = LIVE_RESULTS / f"{name}.json"
    if not file.exists():
        pytest.skip(f"results/live/{name}.json not built yet")
    return json.loads(file.read_text())


@pytest.fixture(scope="module")
def scores():
    if not (LIVE_RESULTS / "pilot_scores.csv").exists():
        pytest.skip("results/live/pilot_scores.csv not built yet")
    return load_tables()["pilot_scores"]


def without(payload, name):
    return {k: v for k, v in payload.items() if k != name}


def test_graders_agree_with_the_bank():
    parity = stored("grader_parity")
    for part in (parity[f] for f in ("mmlu_pro", "livecodebench") if f in parity):
        assert part["agreement"] >= part["target"]
        assert sum(part["counts"].values()) == part["cells"] == sum(m["cells"] for m in part["per_model"].values())
        assert part["counts"]["ours_0_bank_0"] + part["counts"]["ours_1_bank_1"] == part["agree"]


def test_the_sandbox_held():
    box = stored("sandbox_check")
    assert box["all_ok"] and all(box["checks"].values()) and "none" in box["flags"]


def test_the_api_did_what_the_docs_say():
    check = stored("api_check")
    assert check["all_ok"] and all(m["equal"] for m in check["prices"]["models"].values())


def test_pilot_and_plan_rebuild_from_the_committed_tables(scores):
    for again, name in zip(module("pilot_report").build(), ("pilot", "plan"), strict=True):
        assert json.loads(json.dumps(clean(again))) == without(stored(name), "meta")


def test_only_calibration_tasks_were_sent_and_the_cap_held(scores):
    manifest, config = load_manifest(), load_config()
    calibration = set(manifest.loc[manifest["split"] == "cal", "task_id"])
    assert set(scores["task_id"]) <= calibration
    spend = load_tables()["pilot_spend"]
    assert spend["billed_usd"].sum() <= config.cap("2A")
    assert scores["billed_cost_usd"].sum() <= spend["billed_usd"].sum() + 1e-9


def test_batches_cost_half_and_no_column_holds_text(scores):
    batch = scores["run"].map(lambda r: load_config().runs[r].mode == "batch")
    done = scores["status"] == "succeeded"
    for rows, share in ((scores[batch & done], 0.5), (scores[~batch & done], 1.0)):
        pd.testing.assert_series_equal(rows["billed_cost_usd"], rows["list_cost_usd"] * share, check_names=False)
    longest = scores.select_dtypes(["object", "string"]).apply(lambda c: c.dropna().astype(str).str.len().max())
    assert longest.max() <= 40, longest


def test_the_judge_check_follows_from_the_committed_verdicts_and_scores(scores):
    found = stored("judge_check")
    assert json.loads(json.dumps(clean(module("judge_report").build()))) == without(found, "meta")
    verdicts = pd.read_csv(LIVE_RESULTS / "judge_verdicts.csv")
    joined = verdicts.merge(scores, on=["task_id", "arm", "run"], validate="one_to_one")
    assert len(joined) == found["answers"] == load_config().judge["answers"]
    label = joined["quality"].map({1: "right", 0: "wrong"}).where(joined["parse_ok"], "no_letter")
    assert label.tolist() == joined["grader"].tolist()
    unread = scores[(scores["family"] == "mmlu_pro") & ~scores["parse_ok"]]
    assert found["parse_failures"]["answers"] == len(unread)  # every parse failure was judged

    from sklearn.metrics import cohen_kappa_score

    given = verdicts[verdicts["judge"] != "no_verdict"]
    assert found["kappa"]["value"] == pytest.approx(
        cohen_kappa_score(given["grader"] == "right", given["judge"] == "match"))


def test_no_verdict_is_among_the_scores(scores):
    assert set(scores["family"]) == {"mmlu_pro", "livecodebench"} and "judge" not in set(scores["run"])
    stored("judge_check")
    text = pd.read_csv(LIVE_RESULTS / "judge_verdicts.csv").select_dtypes(["object", "string"])
    assert text.apply(lambda c: c.dropna().astype(str).str.len().max()).max() <= 40


def test_pages_are_current():
    stored("pilot")
    numbers = module("live_numbers")
    assert numbers.render() == numbers.OUT.read_text(), "stale, run `make live-report`"
    for file, tables in ((numbers.REPORT, numbers.report_with_tables),
                         (numbers.REPORT_2B, numbers.report_2b_with_tables),
                         (numbers.REPORT_2C, numbers.report_2c_with_tables)):
        if file.exists():
            assert tables(file.read_text()) == file.read_text(), f"{file.name} is stale, run `make live-report`"


@pytest.mark.parametrize("name", ["quality_cost", "token_breakdown", "frontier_pooled", "frontier_by_family", "effort",
                                  "category_heatmap", "learning_curve", "oracle_two_samples", "effort_frontier",
                                  "effort_steps", "saving", "escalation", "escalation_why"])
def test_live_figures_come_with_their_data(name):
    png, csv = FIGURES / "live" / f"{name}.png", FIGURES / "live" / f"{name}.csv"
    if not png.exists():
        pytest.skip(f"figures/live/{name}.png not built yet")
    import matplotlib.image as image

    assert min(image.imread(png).shape[:2]) > 900 and len(pd.read_csv(csv))


# Gate 2B


GATE_2C_RUNS = ("dsmoke", "d0", "d1", "d2")


def built(name):
    file = LIVE_RESULTS / f"{name}.csv"
    if not file.exists():
        pytest.skip(f"results/live/{name}.csv not built yet")
    return pd.read_csv(file)


def test_every_task_and_arm_of_the_gate_has_exactly_one_row():
    """Run by run, and then the table that the resume prompt asks for, across the runs."""
    rows, config, m = built("eval_scores"), load_config(), load_manifest()
    dropped = rows[(rows["run"] == "c0") & (rows["arm"] == "haiku-low")]  # its first chunks, until it was refused
    assert dropped.groupby("family").size().to_dict() == {"livecodebench": 50, "mmlu_pro": 50}
    for name in ("b0", "b1", "c0", "c1", "c2"):
        mine = rows[(rows["run"] == name) & rows["arm"].isin(config.runs[name].arms)]
        assert len(mine) == (rows["run"] == name).sum() - (len(dropped) if name == "c0" else 0)
        wanted = [(s.arm, s.task_id, s.sample_index, s.prompt) for s in run_specs(config, name, m)]
        assert sorted(mine[["arm", "task_id", "sample_index", "prompt"]].itertuples(index=False, name=None)) == sorted(
            wanted), name
        given_up = mine[mine["status"] != "succeeded"]
        assert (given_up["attempts"] == config.batch["max_attempts"]).all() and (given_up["quality"] == 0).all()
    # Gate 2C's answers are appended to this table. Its runs have a test of their own.
    assert set(rows["run"]) - set(GATE_2C_RUNS) == {"bsmoke", "b0", "b1", "cprobe", "c0", "c1", "c2"}

    from tollgate.live.evaluation import CLAUDE5, load_answers

    answers, kept = load_answers(), config.runs["c1"].tasks["mmlu_pro"]
    for (family, sample), count in {("mmlu_pro", 0): kept, ("livecodebench", 0): 967, ("mmlu_pro", 1): 500,
                                    ("livecodebench", 1): 200}.items():
        asked = m[(m["split"] == "eval") & (m["family"] == family) & (m["order"] < count)]["task_id"]
        got = answers[(answers["split"] == "eval") & (answers["family"] == family)
                      & (answers["sample_index"] == sample)]
        assert sorted(zip(got["arm"], got["task_id"], strict=True)) == sorted((a, t) for a in CLAUDE5 for t in asked)
    assert set(answers.loc[answers["family"] == "mmlu_pro", "prompt"]) == {"answer_only"}


def test_the_banks_mmlu_pro_prompt_was_never_sent_after_the_stop():
    rows, stopped = built("eval_scores"), "2026-12-23T16:40:00Z"
    old = rows[(rows["family"] == "mmlu_pro") & (rows["prompt"] == "bank")]
    assert set(old["run"]) == {"bsmoke", "b0", "b1"} and old["sent_at"].max() < stopped
    assert rows.loc[rows["arm"] == "haiku-off", "sent_at"].max() < stopped
    assert (rows.loc[(rows["family"] == "mmlu_pro") & (rows["sent_at"] > stopped), "prompt"] == "answer_only").all()


def test_gate_2b_kept_to_its_cap_and_batches_cost_half():
    rows, spend, config = built("eval_scores"), built("eval_spend"), load_config()
    rows = rows[~rows["run"].isin(GATE_2C_RUNS)]
    limit = LIVE_RESULTS / "eval_token_limit.csv"
    everything = pd.concat([rows, pd.read_csv(limit)]) if limit.exists() else rows
    assert spend["billed_usd"].notna().all() and spend["billed_usd"].sum() <= config.cap("2B") == 70
    batch = everything["run"].map(lambda r: config.runs[r].mode == "batch")
    done = everything["status"] == "succeeded"
    for part, share in ((everything[batch & done], 0.5), (everything[~batch & done], 1.0)):
        pd.testing.assert_series_equal(part["billed_cost_usd"], part["list_cost_usd"] * share, check_names=False)
    # Failed attempts are not billed, so the answers and the ledger must agree to the cent.
    assert everything["billed_cost_usd"].sum() == pytest.approx(spend["billed_usd"].sum(), abs=1e-6)


def test_gate_2b_tables_hold_the_pilots_columns_and_no_text():
    for name in ("eval_scores", "eval_token_limit"):
        if name == "eval_token_limit" and not (LIVE_RESULTS / f"{name}.csv").exists():
            continue
        rows = built(name)
        assert rows.columns.tolist() == load_tables()["pilot_scores"].columns.tolist()
        longest = rows.select_dtypes(["object", "string"]).apply(lambda c: c.dropna().astype(str).str.len().max())
        assert longest.max() <= 40, longest


def test_the_side_check_asks_every_cut_off_answer_again_and_stays_out_of_the_main_table():
    rows, again = built("eval_scores"), built("eval_token_limit")
    from tollgate.live.evaluation import CLAUDE5

    cut = rows[(rows["outcome"] == "truncated") & rows["arm"].isin(CLAUDE5) & (
        (rows["run"] == "c1") | ((rows["run"] == "b1") & (rows["family"] == "livecodebench")))]
    assert set(again["run"]) == {"c4"} and "c4" not in set(rows["run"])
    assert sorted(zip(cut["arm"], cut["task_id"], strict=True)) == sorted(zip(again["arm"], again["task_id"],
                                                                              strict=True))


def test_the_evaluation_and_the_headline_rebuild_from_the_committed_tables():
    """The whole analysis takes minutes, so this rebuilds what the answer rests on: the arms and the headline's gain.
    `make live-report` rebuilds everything."""
    built("eval_scores")
    report, found = module("routing_report"), stored("routing")
    data = report.load()
    again = report.evaluation(data, load_config().cap("2B"))
    assert json.loads(json.dumps(clean(again))) == without(stored("evaluation"), "meta")
    table, _, _ = report.E.table(data["answers"], data["bank"], "eval")
    for row, at in zip(report.A.headline_of(table, resamples=40), ("at_25pct", "at_50pct"), strict=True):
        assert row["gain"]["mean"] == pytest.approx(found["headline"][at]["gain"], abs=1e-12)
        assert row["gain"]["splits"] == 60
    assert found["resamples"] == report.A.RESAMPLES == 1000 and found["largest_path_difference"] < 1e-9
    top = found["headline"]["at_25pct"]
    assert found["headline"]["answer"] == report.sentence(top["gain_spread"], top["gain_interval"])
    assert (top["workload"], top["menu"], top["router"], top["protocol"], top["budget"]) == (
        "pooled", "claude5", "category", "60_splits", 0.25)


def test_the_new_gate_checked_prices_and_graders_before_it_spent():
    check, limits = stored("api_check_2b"), stored("grader_parity")["gate_2b"]
    assert check["all_ok"] and all(m["equal"] for m in check["prices"]["models"].values())
    assert all(limits[f]["agreement"] >= limits[f]["target"] for f in ("mmlu_pro", "livecodebench"))


def test_the_stop_rule_on_cost_was_applied_each_time_and_followed():
    rule, run = stored("stop_rule")["applied"], load_config().runs["c1"]
    assert all(a["total_at_the_kept_size_usd"] <= a["cap_usd"] == 70 and not a["in_flight_usd"] for a in rule)
    assert run.tasks == {"mmlu_pro": rule[-1]["mmlu_pro_kept"], "livecodebench": 967}
    assert [a["mmlu_pro_planned"] for a in rule[:2]] == [1500, 4000]
    # The larger run had a condition of its own, and it was checked before anything of the run was sent.
    assert not rule[1]["answers"]
    assert all(a["total_with_the_safety_factor_usd"] <= a["ask_above_usd"] == 60 for a in rule[1:])
    built("eval_scores")  # the third time comes after block 1 of the main run
    assert [a["when"] for a in rule] == ["after the calibration", "before the main run, with more tasks",
                                         "after block 1"]


def test_the_probe_and_the_calibration_passed_before_the_main_run():
    probe, check = stored("probe_check"), stored("api_check_2b_probe")
    assert probe["passed"] and all(probe["checks"].values()) and check["all_ok"]
    assert sum(r["answers"] for r in probe["arms"]) == 70 and not sum(r["refused"] for r in probe["arms"])
    found = stored("calibration_check")
    assert not found["stop"] and found["total_usd"] < found["cap_usd"]
    assert sum(r["answers"] for r in found["arms"]) == 5 * 256 + 100
    # The rule for haiku-low applied, so no open run may ask it anything.
    assert found["drop_haiku_low"] and load_config().arms["haiku-low"].retired
    assert not [r.id for r in load_config().open_runs if "haiku-low" in r.arms]


def test_the_refusals_of_block_1_are_counted_and_our_requests_had_not_changed():
    found = stored("refusal_check")
    same = found["our_requests_did_not_change"]
    assert same["identical"] == same["requests"] == 1080
    b1 = [r for r in found["runs"] if r["run"] == "b1"]
    assert sum(r["of"] for r in b1) == 6 * (375 + 242)
    assert sum(r["refused"] for r in found["runs"]) == sum(found["refusal_categories"].values())
    assert sum(c["refused"] for c in found["block_1_by_category"]) == sum(
        r["refused"] for r in b1 if r["family"] == "mmlu_pro")
    # What the API says about a refusal is Anthropic's own text. No model answer is stored.
    assert all("Terms of Service" in x for x in found["what_the_api_says"])


def test_what_was_refused_since_the_new_prompt_agrees_with_the_score_tables():
    found, t = stored("refusals_since"), pd.concat([built("eval_scores"), built("eval_token_limit")])
    t = t[t["run"].isin(found["runs"])]
    refused = t[t["outcome"] == "refused"]
    for r in found["by_prompt"]:
        mine = t[(t["family"] == r["family"]) & (t["prompt"] == r["prompt"])]
        assert (r["requests"], r["refused"]) == (len(mine), (mine["outcome"] == "refused").sum())
        assert sum(r["categories"].values()) == r["refused"]
    assert sorted((r["task_id"], x["arm"], x["run"]) for r in found["tasks"] for x in r["refused"]) == sorted(
        refused[["task_id", "arm", "run"]].itertuples(index=False, name=None))
    assert found["billed_usd"] == pytest.approx(refused["billed_cost_usd"].sum())


def test_every_time_out_of_the_gate_had_its_second_try():
    again = stored("time_limit_again")["claude"]["rows"]
    t = pd.concat([built("eval_scores"), built("eval_token_limit")])
    late = t[t["outcome"] == "time_limit"]
    failed_twice = sorted((r["task_id"], r["arm"], r["run"]) for r in again if not r["passed_the_second_time"])
    assert failed_twice == sorted(late[["task_id", "arm", "run"]].itertuples(index=False, name=None))


# Gate 2C


def test_the_code_of_gate_2c_was_checked_on_made_up_data():
    found = stored("escalation_check")
    worlds = {(r["world"], r["budget"]): r for r in found["worlds"]}
    assert found["made_up"] and len(worlds) == 4
    for budget in (0.25, 0.50):
        nothing, something = worlds["nothing", budget], worlds["something", budget]
        assert nothing["mean_gain_over_category"] < 0 and nothing["claims_a_gain"] == 0
        assert abs(nothing["escalation_minus_category_with_probe_paid"]) < 0.002
        assert something["mean_gain_over_category"] > 0.003 and something["claims_a_gain"] >= 0.8
        for world in (nothing, something):  # the interval is not too narrow
            assert world["covers_the_truth"] >= 0.9 and world["sd_of_the_resamples"] >= world["sd_of_the_estimate"]
            control = world["quality_on_six_splits"]
            assert abs(control["shuffled"] - control["category_probe"]) < 0.002  # what the envelope's hindsight adds
            assert control["random"] < control["category_probe"]
    assert all(abs(g["found"] - g["closed_form"]) < 0.002 for g in found["known"]["gain"])
    assert found["known"]["random_escalation_largest_distance_from_the_line"] < 1e-12
    same = found["saving"]["router_equals_mix"]
    assert max(map(abs, same["saving"])) < 1e-9 and same["gain"] == [0] * 5
    assert found["saving"]["one_plan_at_half_the_price"]["saving"] == pytest.approx(0.5)


def test_the_public_tests_are_a_signal_and_hold_no_grade():
    table = pd.read_csv(LIVE_RESULTS / "public_tests.csv")
    assert set(table["arm"]) == {"haiku-med", "haiku-high"} and "quality" not in table.columns
    assert not table.duplicated(["task_id", "arm", "sample_index"]).any()
    ran = table[table["ran"]]
    assert (ran["tests_passed"] <= ran["public_tests"]).all() and (table.loc[~table["ran"], "tests_passed"] == 0).all()
    assert (ran["all_passed"] == (ran["tests_passed"] == ran["public_tests"])).all()
    assert not (table["timed_out"] & table["all_passed"]).any()


def test_gate_2c_asked_what_gate_2b_asked_with_another_arm_and_kept_to_its_cap():
    rows, spend, config, m = built("eval_scores"), built("effort_spend"), load_config(), load_manifest()
    assert {config.runs[r].gate for r in GATE_2C_RUNS} == {"2C"} and set(spend["run"]) <= set(GATE_2C_RUNS)
    mine = rows[rows["run"].isin(GATE_2C_RUNS)]
    assert set(mine["arm"]) == {"opus-low", "opus-med"} and set(mine["prompt"]) == {"answer_only", "bank"}
    assert set(mine.loc[mine["family"] == "mmlu_pro", "prompt"]) == {"answer_only"}
    key = ["arm", "task_id", "sample_index", "prompt"]
    whole = stored("effort")["finished"] if (LIVE_RESULTS / "effort.json").exists() else {}
    for name in GATE_2C_RUNS[1:]:
        got = list(mine.loc[mine["run"] == name, key].itertuples(index=False, name=None))
        wanted = {(s.arm, s.task_id, s.sample_index, s.prompt) for s in run_specs(config, name, m)}
        assert len(got) == len(set(got)) and set(got) <= wanted, name
        for arm, done in whole.items():  # an arm that finished has every answer of every run
            if done:
                assert {g for g in got if g[0] == arm} == {w for w in wanted if w[0] == arm}, (name, arm)
    # The same checks on the money as for Gate 2B: under the cap, batches at half price, the ledger to the cent.
    assert spend["billed_usd"].notna().all() and spend["billed_usd"].sum() <= config.cap("2C") == 50
    batch, done = mine["run"].map(lambda r: config.runs[r].mode == "batch"), mine["status"] == "succeeded"
    for part, share in ((mine[batch & done], 0.5), (mine[~batch & done], 1.0)):
        pd.testing.assert_series_equal(part["billed_cost_usd"], part["list_cost_usd"] * share, check_names=False)
    assert mine["billed_cost_usd"].sum() == pytest.approx(spend["billed_usd"].sum(), abs=1e-6)


def test_the_money_rule_of_gate_2c_was_applied_twice_and_held():
    spend, cap = built("effort_spend"), load_config().cap("2C")
    for name, stage, run in (("effort_calibration", "calibration", "d0"), ("effort_after_block_1", "block1", "d1")):
        found = stored(name)
        assert (found["stage"], found["run"], found["cap_usd"]) == (stage, run, cap)
        assert found["both_arms_fit"] and found["leaves_the_wide_menu"] == []
        assert found["spent_usd"] + sum(found["rest_usd"].values()) == pytest.approx(found["total_usd"])
        assert found["total_usd"] < found["total_with_the_safety_factor_usd"] < cap
        # What the gate cost in the end lies under what the rule had allowed for.
        assert spend["billed_usd"].sum() < found["total_with_the_safety_factor_usd"]
    assert stored("effort")["spend"]["total"]["billed_usd"] == pytest.approx(spend["billed_usd"].sum())
    assert stored("effort")["spend"]["chunks_not_settled"] == 0


def test_no_answer_of_gate_2c_was_stopped_by_the_time_limit():
    rows, again = built("eval_scores"), stored("time_limit_again_2c")
    mine = rows[rows["run"].isin(GATE_2C_RUNS)]
    assert (mine["outcome"] == "time_limit").sum() == again["claude"]["answers"] == 0
    assert again["seconds_per_test"] == 6 and (mine["attempts"] == 1).all()


def test_part_a_rebuilds_from_the_committed_tables_and_leaves_claude5_alone():
    found, routing, rows = stored("effort"), stored("routing"), built("eval_scores")
    assert found["finished"] == {"opus-low": True, "opus-med": True} and found["tasks"]["left_out"] == []
    assert found["tasks"]["in_the_table"] == {"livecodebench": 967, "mmlu_pro": 4000}
    assert found["menus"]["wide"] == [*found["menus"]["claude5"][:-1], "opus-low", "opus-med", "opus-xhigh"]
    assert found["resamples"] == 1000 and found["largest_path_difference"] < 1e-9
    # The single arms, straight from the table of answers, with the pooled weights of the bank.
    arms = {(r["workload"], r["arm"]): r for r in found["arms"]}
    first = rows[(rows["run"] == "d1") & (rows["sample_index"] == 0)]
    for arm in ("opus-low", "opus-med"):
        q = first[first["arm"] == arm].groupby("family")["quality"].mean()
        assert arms["mmlu_pro", arm]["quality"]["share"] == pytest.approx(q["mmlu_pro"])
        assert arms["livecodebench", arm]["quality"]["share"] == pytest.approx(q["livecodebench"])
        pooled = (11904 * q["mmlu_pro"] + 967 * q["livecodebench"]) / (11904 + 967)
        assert arms["pooled", arm]["quality"]["share"] == pytest.approx(pooled)
        assert arms["pooled", arm]["thinking_tokens"] is not None and arms["pooled", arm]["cut_off"]["share"] == 0
    # The narrow menu on the table of seven arms is Gate 2B's headline, number for number.
    cell = {(r["workload"], r["menu"], r["router"], r["budget"]): r for r in found["frontiers"]}
    for budget in (0.25, 0.50):
        known, mine = routing["headline"][f"at_{100 * budget:.0f}pct"], cell["pooled", "claude5", "category", budget]
        assert (mine["quality"], mine["mix"], mine["gain"]) == pytest.approx(
            (known["quality"], known["mix"], known["gain"]))
        assert mine["gain_interval"] == known["gain_interval"]
    # The number is the difference of the two best mixes, and a larger menu never lowers a best mix.
    for name, budget in (("number", 0.25), ("at_50pct", 0.50)):
        row = found[name]
        assert (row["workload"], row["budget"]) == ("pooled", budget)
        assert row["mix_difference"] == pytest.approx(
            cell["pooled", "wide", "category", budget]["mix"] - cell["pooled", "claude5", "category", budget]["mix"])
        assert row["mix_interval"]["low"] <= row["mix_difference"] <= row["mix_interval"]["high"]
    assert all(r["mix_difference"] >= -1e-12 for r in found["menu_difference"])
    # Each new arm against the reference: the two statements that the plan fixed.
    for r in found["against_reference"]:
        low, high = r["interval"]["low"], r["interval"]["high"]
        assert r["margin"] == 0.01 and r["interval_excludes_zero"] == (not low <= 0 <= high)
        assert r["interval_above_minus_margin"] == (low > -r["margin"])


def test_part_c_on_the_wide_menu_scores_the_category_router_as_part_a_does():
    found, effort = stored("escalation_wide"), stored("effort")
    assert (found["menu"], found["probe"], found["primary"]) == ("wide", "haiku-med", "logistic")
    assert found["options"] == effort["menus"]["wide"] and found["resamples"] == 1000
    assert found["largest_difference_between_the_two_paths"] < 1e-9
    cell = {(r["workload"], r["router"], r["budget"]): r for r in effort["frontiers"] if r["menu"] == "wide"}
    for name, budget in (("number", 0.25), ("at_50pct", 0.50)):
        row, known = found[name], cell["pooled", "category", budget]
        assert (row["workload"], row["policy"], row["budget"]) == ("pooled", "logistic", budget)
        assert row["category"] == pytest.approx(known["quality"]) and row["mix"] == pytest.approx(known["mix"])
        assert row["gain_over_category"]["mean"] == pytest.approx(row["quality"] - row["category"])
    assert {r["policy"] for r in found["policies"] if "gain_over_category_interval" in r} == {"logistic"}


def test_part_b_is_the_gain_of_gate_2b_in_other_units():
    found, headline = stored("saving"), stored("routing")["headline"]
    assert found["added_after_the_results_were_known"] and found["menu"] == "claude5"
    assert found["resamples"] == 1000 and found["largest_difference_from_gate_2b"] < 1e-9
    for name, budget in (("number", 0.25), ("at_50pct", 0.50)):
        row, known = found[name], headline[f"at_{100 * budget:.0f}pct"]
        assert (row["workload"], row["router"], row["budget"]) == ("pooled", "category", budget)
        assert row["gain"] == known["gain"] and row["gain_interval"] == known["gain_interval"]
        # The router spends the budget, so what the mix pays for the same quality gives the saving.
        assert row["mix_reaches_in_splits"] == row["splits"] == 60 and row["mix_needs"] > budget
        assert row["saving_interval"]["low"] < row["saving"] < row["saving_interval"]["high"]


def test_part_c_scores_the_category_router_exactly_as_gate_2b_did():
    found, headline = stored("escalation"), stored("routing")["headline"]
    assert (found["menu"], found["probe"], found["primary"]) == ("claude5", "haiku-med", "logistic")
    assert found["resamples"] == 1000 and found["largest_difference_from_gate_2b"] < 1e-9
    assert found["largest_difference_between_the_two_paths"] < 1e-9
    for name, budget in (("number", 0.25), ("at_50pct", 0.50)):
        row, known = found[name], headline[f"at_{100 * budget:.0f}pct"]
        assert (row["workload"], row["policy"], row["budget"]) == ("pooled", "logistic", budget)
        assert row["category"] == pytest.approx(known["quality"]) and row["mix"] == pytest.approx(known["mix"])
        assert row["gain_over_category"]["mean"] == pytest.approx(row["quality"] - row["category"])
    cell = {(r["workload"], r["policy"], r["budget"]): r for r in found["policies"]}
    for budget in (0.25, 0.50):  # a probe that is paid for and not used costs quality, and random escalation more
        paid, random = (cell["pooled", p, budget]["gain_over_category"]["mean"] for p in ("category_probe", "random"))
        assert random < paid < 0
    # One primary variant: nothing else has an interval that could be picked afterwards.
    assert {r["policy"] for r in found["policies"] if "gain_over_category_interval" in r} == {"logistic"}


def test_the_table_of_mlflow_runs_holds_no_number_of_its_own():
    file = LIVE_RESULTS / "escalation_runs.csv"
    if not file.exists():
        pytest.skip("results/live/escalation_runs.csv not built yet")
    runs, found = pd.read_csv(file), stored("escalation")
    assert not runs.duplicated(["menu", "predictor", "fit_share"]).any()
    primary = runs[(runs["menu"] == "claude5") & (runs["predictor"] == "logistic") & (runs["fit_share"] == 0.3)].iloc[0]
    number = found["number"]
    assert primary["gain_over_category_25"] == pytest.approx(number["gain_over_category"]["mean"])
    assert primary["gain_over_category_25_low"] == pytest.approx(number["gain_over_category_interval"]["low"])
    assert primary["quality_25"] == pytest.approx(number["quality"]) and primary["resamples"] == 1000
