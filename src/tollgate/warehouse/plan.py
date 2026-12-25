"""The plan of the category router when it is fitted on all evaluation tasks: which share of a category goes where.

It comes from the existing routing code, `analysis.plan`, as `analysis.shadow_prices` calls it. No new math. The plan
is fitted and scored on the same tasks, so every number that follows from it is in sample. The file is committed, so
the warehouse rebuilds from a clone. Run it: `python -m tollgate.warehouse.plan`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from tollgate.live import analysis as A
from tollgate.live import effort as F
from tollgate.live import routing as R
from tollgate.warehouse import PLAN_FILE

WORKLOAD = "pooled"
COLUMNS = ["menu", "budget_share", "category", "arm", "share"]
SMALLEST = 1e-12  # a share under this is the solver's rounding and is left out


def tables() -> dict[str, R.Table]:
    """Each menu's arms on the evaluation tasks that all seven arms answered, as part A of Gate 2C has them."""
    ev, _, _ = F.table(F.load_answers(), "eval", F.WIDE)
    return {menu: ev.menu(names, ref) for menu, (names, ref) in F.menus().items()}


def plans(fractions: tuple[float, ...] = F.FRACTIONS) -> dict[tuple[str, float], tuple[R.Table, dict]]:
    """The plan at every budget on both menus, with the table it was fitted and scored on."""
    out = {}
    for menu, t in tables().items():
        for fraction in fractions:
            found = A.plan("category", t, t, WORKLOAD, fraction)
            if found is None:
                raise ValueError(f"{menu}: no plan fits {fraction:.0%} of the reference's cost")
            out[menu, fraction] = (t, found)
    return out


def category_plan() -> pd.DataFrame:
    """One row per menu, budget, category, and arm that gets any of it."""
    rows = []
    for (menu, fraction), (t, found) in plans().items():
        for category in dict.fromkeys(t.category.tolist()):
            x = found["x"][t.category == category]
            if np.abs(x - x[0]).max() > SMALLEST:
                raise ValueError(f"{menu} at {fraction}: the plan is not the same for every task of {category}")
            rows += [(menu, fraction, category, arm, float(share)) for arm, share in zip(t.names, x[0], strict=True)
                     if share > SMALLEST]
    return pd.DataFrame(rows, columns=COLUMNS)


def write(file: Path = PLAN_FILE) -> Path:
    frame = category_plan()
    for column in ("budget_share", "share"):
        frame[column] = frame[column].map(repr)  # every digit, so the file holds what the solver gave
    file.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(file, index=False)
    return file


if __name__ == "__main__":
    print(write())
