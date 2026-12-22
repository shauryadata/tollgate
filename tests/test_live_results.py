"""The committed live results: do they follow from the committed tables, and do the pages follow from them?"""

import importlib.util
import json

import pandas as pd
import pytest

from tollgate.live.bank import load_manifest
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
    assert spend["billed_usd"].sum() <= config.caps["usd"]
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
    if numbers.REPORT.exists():
        assert numbers.report_with_tables(numbers.REPORT.read_text()) == numbers.REPORT.read_text()


@pytest.mark.parametrize("name", ["quality_cost", "token_breakdown"])
def test_live_figures_come_with_their_data(name):
    png, csv = FIGURES / "live" / f"{name}.png", FIGURES / "live" / f"{name}.csv"
    if not png.exists():
        pytest.skip(f"figures/live/{name}.png not built yet")
    import matplotlib.image as image

    assert min(image.imread(png).shape[:2]) > 900 and len(pd.read_csv(csv))
