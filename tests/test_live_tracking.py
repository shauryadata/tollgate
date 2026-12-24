"""The MLflow runs of Gate 2C: what is logged comes back in the small table, and nothing else does."""

from tollgate.live import tracking


def test_the_export_has_the_newest_run_of_each_kind_and_no_ids(tmp_path):
    store, note = tmp_path / "mlruns", tmp_path / "note.txt"
    note.write_text("a file that belongs to the run")
    runs = [{"params": {"menu": "claude5", "predictor": "logistic", "fit_share": 0.3, "signals": 9},
             "metrics": {"gain_25": 0.01, "auc": 0.7, "nothing": None}},
            {"params": {"menu": "claude5", "predictor": "boosted", "fit_share": 0.3, "signals": 9},
             "metrics": {"gain_25": -0.02}}]
    tracking.log(runs, [note], store)
    runs[0]["metrics"]["gain_25"] = 0.03  # the same kind of run once more: the newer one counts
    tracking.log(runs[:1], [], store)
    table = tracking.export(store)
    assert table[tracking.KEYS].to_numpy().tolist() == [["claude5", "boosted", 0.3], ["claude5", "logistic", 0.3]]
    assert table["gain_25"].tolist() == [-0.02, 0.03] and table["auc"].isna().tolist() == [True, False]
    assert not {"run_id", "start_time", "artifact_uri"} & set(table.columns) and "nothing" not in table.columns
    assert any(store.rglob("note.txt"))
