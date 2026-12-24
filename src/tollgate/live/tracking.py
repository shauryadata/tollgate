"""MLflow tracking for Gate 2C, part C, in a local file store.

MLflow keeps, for every run, the settings that went in, the numbers that came out, and the files that belong to it,
and shows them side by side on a local page. The runs folder `mlruns/` is not in git. What is committed is a small
table of the runs, results/live/escalation_runs.csv. Every number in it also stands in a results file, which is where
the report reads it. Nothing here goes to a server.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from tollgate.paths import ROOT

STORE = ROOT / "mlruns"
EXPERIMENT = "gate-2c-escalation"
KEYS = ["menu", "predictor", "fit_share"]  # one run for each


def mlflow_at(store: Path = STORE):
    # MLflow 3.18 keeps its file store in maintenance mode and asks for this before it will use one.
    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    mlflow.set_tracking_uri(store.resolve().as_uri())
    mlflow.set_experiment(EXPERIMENT)
    return mlflow


def log(runs: list[dict], files: list[Path], store: Path = STORE) -> None:
    """One MLflow run for each entry: its parameters, its metrics, and the files next to it."""
    mlflow = mlflow_at(store)
    for r in runs:
        name = "-".join(str(r["params"][k]) for k in KEYS)
        with mlflow.start_run(run_name=name):
            mlflow.log_params(r["params"])
            mlflow.log_metrics({k: v for k, v in r["metrics"].items() if v is not None})
            for file in files:
                mlflow.log_artifact(str(file))


def export(store: Path = STORE) -> pd.DataFrame:
    """The newest run for each menu, predictor, and fit share, with its parameters and metrics.

    Run ids and times change with every run, so they stay out of the table.
    """
    runs = mlflow_at(store).search_runs(experiment_names=[EXPERIMENT], order_by=["attributes.start_time DESC"])
    runs = runs.rename(columns=lambda c: c.removeprefix("params.").removeprefix("metrics."))
    columns = KEYS + sorted(c for c in runs.columns if c not in KEYS and "." not in c and c not in (
        "run_id", "experiment_id", "status", "artifact_uri", "start_time", "end_time"))
    runs = runs.drop_duplicates(KEYS, keep="first")[columns]
    return runs.assign(fit_share=runs["fit_share"].astype(float)).sort_values(KEYS).reset_index(drop=True)
