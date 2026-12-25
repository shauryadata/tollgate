"""Write the seeds of the dbt project from the config and from the constants of the analysis.

The arms, the runs, the prices, and the caps come out of `configs/live.toml`. The menus, the steps of effort, the sizes
of the families, the prompt that counts, and the budgets are constants of the analysis code. Nothing here is typed by
hand, and tests/test_warehouse.py fails if a committed seed differs from what this gives.
Run it: `python -m tollgate.warehouse.seeds`.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from tollgate.live import effort as F
from tollgate.live import evaluation as E
from tollgate.live import routing as R
from tollgate.live.config import MODES, Config, load_config
from tollgate.warehouse import SEEDS

Seed = tuple[tuple[str, ...], list[tuple]]
JUDGE = "judge"  # the judge's requests are in the spend table under this name, and the config has no run for them


def text(value) -> str:
    """A cell as dbt will read it. A float keeps every digit, a missing value is empty."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return repr(value) if isinstance(value, float) else str(value)


def tables(config: Config | None = None) -> dict[str, Seed]:
    """Every seed as its header and its rows."""
    c = config or load_config()
    counted = set(E.RUNS + F.RUNS)
    runs = [(r.id, r.gate, r.purpose, r.mode, r.sample_index, r.split, r.id in counted, i)
            for i, r in enumerate(c.runs.values())]
    runs.append((JUDGE, c.judge["gate"], "The judge reads a sample of the pilot's answers", "batch", None, None,
                 False, len(runs)))
    menus = F.menus()
    steps = [("step", less, more) for less, more in F.STEPS] + [("against_reference", F.REF, arm) for arm in F.NEW_ARMS]
    return {
        "seed_arms": (("arm", "model", "thinking", "effort", "retired_on", "position"),
                      [(a.id, a.model, a.thinking, a.effort, a.retired.isoformat() if a.retired else None, i)
                       for i, a in enumerate(c.arms.values())]),
        "seed_prices": (("model", "input_usd_per_million", "output_usd_per_million", "max_prompt_tokens"),
                        [(m, float(p.input), float(p.output), p.max_prompt_tokens) for m, p in c.prices.items()]),
        "seed_modes": (("mode", "billed_share_of_list"),
                       [(m, float(c.batch_multiplier) if m == "batch" else 1.0) for m in MODES]),
        "seed_runs": (("run", "gate", "purpose", "mode", "sample_index", "split", "counts", "position"), runs),
        "seed_caps": (("gate", "cap_usd"), [(g, float(c.cap(g))) for g in c.gates]),
        "seed_families": (("family", "tasks_in_bank", "counted_prompt"),
                          [(f, n, E.WORDING[f]) for f, n in R.FAMILY_SIZE.items()]),
        "seed_workload_families": (("workload", "family"),
                                   [(w, f) for w, families in R.WORKLOADS.items() for f in families]),
        "seed_menus": (("menu", "arm", "position", "is_reference"),
                       [(m, arm, i, arm == ref) for m, (names, ref) in menus.items() for i, arm in enumerate(names)]),
        "seed_effort_steps": (("kind", "from_arm", "to_arm", "position"),
                              [(kind, a, b, i) for i, (kind, a, b) in enumerate(steps)]),
        "seed_budgets": (("budget_share",), [(float(f),) for f in F.FRACTIONS]),
    }


def as_csv(seed: Seed) -> str:
    header, rows = seed
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows([text(v) for v in row] for row in rows)
    return out.getvalue()


def write(folder: Path = SEEDS) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for name, seed in tables().items():
        files.append(folder / f"{name}.csv")
        files[-1].write_text(as_csv(seed))
    return files


if __name__ == "__main__":
    for written in write():
        print(written)
