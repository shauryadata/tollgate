"""Log the runs of Gate 2C, part C, to MLflow and write the small table results/live/escalation_runs.csv.

One MLflow run per menu, predictor, and share of fitted tasks. Its parameters and metrics are read from the results
files that the report reads, so MLflow holds no number of its own. The figure and the results file go in as the run's
files. The runs folder `mlruns/` stays out of git. Look at it with:

    MLFLOW_ALLOW_FILE_STORE=true uv run mlflow ui --backend-store-uri mlruns

Sends nothing anywhere.
"""

from tollgate import results
from tollgate.data.splits import BANK_FIT_FRACTION, BANK_SEEDS
from tollgate.live import analysis as A
from tollgate.live import escalation as X
from tollgate.live import tracking
from tollgate.live.config import LIVE_RESULTS
from tollgate.paths import ROOT

FILES = {"claude5": "live/escalation", "wide": "live/escalation_wide"}
FIGURE = ROOT / "figures" / "live" / "escalation.png"


def percent(budget: float) -> str:
    return f"{100 * budget:g}"


def runs_of(menu: str, found: dict) -> list[dict]:
    base = {"menu": menu, "probe": found["probe"], "options": len(found["options"]), "signals": len(found["signals"]),
            "splits": len(BANK_SEEDS), "seed": A.SEED}
    pooled = [r for r in found["policies"] if r["workload"] == "pooled" and r["feasible"]]
    out = []
    for name in (X.PRIMARY, *X.SECONDARY, *X.CONTROLS):
        mine = [r for r in pooled if r["policy"] == name]
        metrics = {}
        for r in mine:
            at = percent(r["budget"])
            metrics |= {f"quality_{at}": r["quality"], f"gain_over_category_{at}": r["gain_over_category"]["mean"],
                        f"gain_over_mix_{at}": r["gain_over_mix"]["mean"]}
            if "gain_over_category_interval" in r:
                metrics |= {f"gain_over_category_{at}_low": r["gain_over_category_interval"]["low"],
                            f"gain_over_category_{at}_high": r["gain_over_category_interval"]["high"]}
        if name == X.PRIMARY:
            for r in found["prediction"]["options"]:
                if r["predictor"] == name and r["option"] == found["probe"]:
                    metrics |= {f"probe_{k}_{r['family']}": r[k] for k in ("auc", "brier", "cost_error")}
        out.append({"params": {**base, "predictor": name, "fit_share": BANK_FIT_FRACTION,
                               "resamples": found["resamples"] if name == X.PRIMARY else 0}, "metrics": metrics})
    for share in X.SHARES:  # the primary predictor with fewer and with more fitted tasks: spread only
        mine = [r for r in found["fit_shares"] if r["share"] == share and r["workload"] == "pooled"]
        metrics = {f"gain_over_category_{percent(r['budget'])}": r["gain_over_category"]["mean"]
                   for r in mine if r["gain_over_category"] is not None}
        out.append({"params": {**base, "predictor": X.PRIMARY, "fit_share": share, "resamples": 0},
                    "metrics": metrics})
    return out


def main() -> None:
    for menu, name in FILES.items():
        file = results.RESULTS / f"{name}.json"
        if file.exists():
            tracking.log(runs_of(menu, results.read(name)), [f for f in (file, FIGURE) if f.exists()])
    table = tracking.export()
    table.to_csv(LIVE_RESULTS / "escalation_runs.csv", index=False, float_format="%.10g", lineterminator="\n")
    print(f"wrote results/live/escalation_runs.csv, {len(table)} runs")


if __name__ == "__main__":
    main()
