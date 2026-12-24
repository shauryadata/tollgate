"""The three reports of Gate 2C from loader to results file, on a made-up world. Few splits and resamples."""

import importlib.util
import json
import sys

import made_up
import numpy as np
import pytest

from tollgate.live import effort as F
from tollgate.live import escalation as X
from tollgate.paths import ROOT
from tollgate.results import clean

PLANNED = made_up.SIZES["eval"]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "experiments" / "live" / f"{name}.py")
    script = importlib.util.module_from_spec(spec)
    sys.modules[name] = script
    spec.loader.exec_module(script)
    return script


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    folder = tmp_path_factory.mktemp("results")
    with pytest.MonkeyPatch.context() as patch:
        made_up.write(folder, patch)
        yield folder


def test_part_a_from_the_rows_to_the_file(world):
    report = module("effort_report")
    data = report.load(world) | {"planned": PLANNED}
    found = json.loads(json.dumps(clean(report.effort(data, resamples=4, workers=1))))
    assert found["finished"] == {"opus-low": True, "opus-med": True} and found["menus"]["wide"] == list(F.WIDE)
    assert found["tasks"]["in_the_table"] == PLANNED and found["tasks"]["left_out"] == []
    assert {(r["workload"], r["arm"]) for r in found["arms"]} == {(w, a) for w in ("pooled", "mmlu_pro",
                                                                                 "livecodebench") for a in F.WIDE}
    assert {r["arm"] for r in found["against_reference"]} == set(F.NEW_ARMS) and len(found["steps"]) == 4 * 3
    number = found["number"]
    assert (number["workload"], number["budget"]) == ("pooled", 0.25) and number["mix_difference"] >= 0
    assert number["mix_interval"]["low"] <= number["mix_difference"] <= number["mix_interval"]["high"]
    assert set(found["shadow_prices"]) == {"claude5", "wide"} and found["largest_path_difference"] < 1e-9
    assert {r["menu"] for r in found["frontiers"]} == {"claude5", "wide"}
    assert found["two_samples"]["tasks"] == {"cal": 0, "eval": sum(made_up.TWICE.values())}
    assert {r["arm"] for r in found["noise"]} == set(F.NEW_ARMS) and len(found["calibration"]) == 4
    assert found["spend"]["cap_usd"] == 50.0 and {r["run"] for r in found["spend"]["runs"]} == {"d0", "d1", "d2"}
    assert all(r["protocol"] == "60_splits" for r in found["optimizers_curse"]) and found["picks"]


def test_part_b_is_gate_2bs_table_read_the_other_way(world):
    found = module("saving_report").saving([], world, resamples=4, workers=1)
    assert found["largest_difference_from_gate_2b"] == 0  # nothing stored, nothing to differ from
    assert found["added_after_the_results_were_known"] and found["menu"] == "claude5"
    assert found["tasks"] == PLANNED and found["number"]["budget"] == 0.25 and found["number"]["router"] == "category"
    rows = [r for r in found["rows"] if r["feasible"] and r["router"] != "oracle"]
    assert rows and all(r["mix_reaches_in_splits"] <= r["splits"] for r in rows)
    for r in (r for r in rows if "saving" in r):
        # Cheaper for the same quality and better for the same cost are one fact, split by split. On average over
        # the splits the two can differ in sign only when the gain is next to nothing.
        assert r["saving"] * r["gain"] >= 0 or abs(r["gain"]) < 0.02
        assert r["saving"] < 1 and r["mix_needs"] > 0


def test_part_c_from_the_rows_to_the_file(world):
    report = module("escalation_report")
    for menu in ("claude5", "wide"):
        data = report.load(menu, world, PLANNED)
        t = data["table"]
        assert t.names == F.menus()[menu][0] and len(t.Q) == sum(PLANNED.values())
        assert data["S"].shape == (len(t.Q), len(X.SIGNALS)) and data["S2"].shape[1] == len(X.SIGNALS) + 1
        assert int(data["second"].has.sum()) == sum(made_up.TWICE.values()) == len(data["differ"])
        found = json.loads(json.dumps(clean(report.escalation(data, menu, resamples=2, workers=1, seeds=(0, 1, 2)))))
        number = found["number"]
        assert (number["workload"], number["policy"], number["budget"]) == ("pooled", X.PRIMARY, 0.25)
        assert set(number["gain_over_category_interval"]) >= {"low", "high"}
        assert found["largest_difference_between_the_two_paths"] < 1e-12
        policies = {r["policy"] for r in found["policies"]}
        assert policies == {X.PRIMARY, *X.SECONDARY, *X.CONTROLS, "category"}
        assert all("gain_over_category_interval" not in r for r in found["policies"] if r["policy"] != X.PRIMARY)
        assert sorted({r["share"] for r in found["fit_shares"]}) == [0.1, 0.3, 0.5, 0.7]
        assert found["second_sample"]["tasks_with_a_second_answer"] == sum(made_up.TWICE.values())
        assert len(found["by_thinking"]) == 2 * X.TENTHS * len(t.names) and len(found["guarantee"]) == 2
        assert {r["answers"] for r in found["asked_twice"]} == {"differ", "agree"}
        assert {r["oracle"] for r in found["ceiling"]} == {"direct", "escalation"}
        reliability = [r for r in found["prediction"]["reliability"] if r["predictor"] == X.PRIMARY]
        assert sum(r["answers"] for r in reliability) == 3 * round(0.7 * 120) + 3 * round(0.7 * 60)
        assert np.isfinite([r["auc"] for r in found["prediction"]["options"] if r["auc"] is not None]).all()
        runs = module("escalation_runs").runs_of(menu, found)
        assert len(runs) == 1 + len(X.SECONDARY) + len(X.CONTROLS) + len(X.SHARES)
        assert "gain_over_category_25_low" in runs[0]["metrics"] and "probe_auc_mmlu_pro" in runs[0]["metrics"]
