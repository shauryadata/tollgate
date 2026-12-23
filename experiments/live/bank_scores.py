"""Write results/live/bank_scores.csv: the bank's answers to every task in use, under this repo's frozen graders.

Our grade and the bank's own score stand side by side. The analysis uses ours, because Claude's answers are graded
the same way. Needs the local bank extract and the containers' record. The table holds no text.
"""

from tollgate.live.bank import load_manifest
from tollgate.live.config import LIVE_RESULTS
from tollgate.live.parity import one_ruler, tasks_in_use


def main() -> None:
    table = one_ruler(tasks_in_use(load_manifest()))
    out = LIVE_RESULTS / "bank_scores.csv"
    table.to_csv(out, index=False, float_format="%.10g", lineterminator="\n")
    same = (table["quality_ours"] == table["quality_bank"]).mean()
    print(f"{table['task_id'].nunique()} tasks, {len(table)} answers, the same score as the bank on {100 * same:.2f}%")
    print(table.groupby([table["task_id"].str.split(":").str[0], "model_id"])[["quality_ours", "quality_bank"]].mean()
          .round(4).to_string())


if __name__ == "__main__":
    main()
