"""Write the small tables that go into git, so that the analysis can be rebuilt without data/live.

They hold ids, scores, token counts, costs, and times. No prompt and no answer text.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from tollgate.data.response_bank import processed_path
from tollgate.live import tables
from tollgate.live.config import LIVE_RESULTS, Config
from tollgate.live.grade import final_answers
from tollgate.live.ledger import Ledger
from tollgate.live.store import Store

SCORES = ["task_id", "family", "arm", "run", "sample_index", "prompt", "quality", "parse_ok", "parsed_answer",
          "outcome", "status", "stop_reason", "attempts", "input_tokens", "output_tokens", "thinking_tokens",
          "list_cost_usd", "billed_cost_usd", "first_text_seconds", "total_seconds", "sent_at"]
SPEND = ["run", "chunk_id", "arm", "family", "mode", "requests", "projected_usd", "worst_case_usd", "billed_usd",
         "basis", "sent_at"]
PLANS = ["run", "arm", "family", "requests", "usd", "basis", "time"]
BANK = ["task_id", "family", "model_id", "quality", "cost_usd", "input_tokens", "output_tokens"]
PREFIX = {"2A": "pilot", "2B": "eval", "2C": "effort"}  # the names of each gate's tables
# Gate 2C asked the tasks of Gate 2B again with other arms. Its scores go under Gate 2B's in the same table, as its
# prompt says. Its spend and its plans have tables of their own, because every gate has its own cap.
SCORES_UNDER = {"2C": "2B"}


class NotGraded(ValueError):
    """Something needs grades that do not exist yet."""


def graded_answers(config: Config, store: Store) -> pd.DataFrame:
    """The last attempt of every answer that the store's gate wanted, with its grade."""
    built = tables.build(config, store)
    finals = final_answers(config, built["requests"], built["responses"])
    finals = finals[finals["gate"] == store.gate]
    grades = tables.read(store, "grades")
    merged = finals.merge(grades, on="request_id", how="left", validate="one_to_one")
    ungraded = int(merged["quality"].isna().sum())
    if ungraded:
        raise NotGraded(f"{ungraded} answers have no grade yet, run `python -m tollgate.live grade` first")
    return merged


def scores_table(config: Config, store: Store) -> pd.DataFrame:
    """One row per wanted answer. Costs cover its last attempt. Failed attempts are not billed."""
    merged = graded_answers(config, store)
    merged["sent_at"] = merged["sent_at"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    order = {run: i for i, run in enumerate(config.runs)}
    arms = {arm: i for i, arm in enumerate(config.arms)}
    merged = merged.assign(r=merged["run"].map(order), a=merged["arm"].map(arms))
    return merged.sort_values(["r", "a", "family", "custom_id"])[SCORES]


def spend_table(config: Config, store: Store) -> pd.DataFrame:
    """One row per chunk that was sent: what it was expected to cost and what it did."""
    rows = []
    for chunk, state in Ledger(store.ledger_file, store.gate, config.cap(store.gate)).chunks.items():
        e = state.estimate
        if state.closed and state.closed.kind == "void":
            continue
        rows.append({"run": e.run, "chunk_id": chunk, "arm": e.arm, "family": e.family, "mode": e.mode,
                     "requests": e.requests, "projected_usd": e.usd, "worst_case_usd": e.worst_usd,
                     "billed_usd": state.closed.usd if state.closed else None,
                     "basis": e.note.removeprefix("output tokens: "), "sent_at": e.time[:19] + "Z"})
    return pd.DataFrame(rows, columns=SPEND)


def plans_table(store: Store) -> pd.DataFrame:
    """What each run was projected to cost just before its first request. Later attempts to start it are dropped."""
    lines = store.plans_file.read_text().splitlines() if store.plans_file.exists() else []
    plans = pd.DataFrame([json.loads(x) for x in lines], columns=[*PLANS, "gate"])
    return plans[plans["gate"] == store.gate].drop_duplicates(["run", "arm", "family"], keep="last")[PLANS]


def bank_table(task_ids: list[str]) -> pd.DataFrame:
    """The bank's five models on the calibration tasks, from the processed bank tables."""
    keys = ["task_id", "model_id"]
    scores = pd.read_parquet(processed_path("scores", "cal"))[[*keys, "family", "quality"]]
    usage = pd.read_parquet(processed_path("responses", "cal"))[[*keys, "cost_usd", "input_tokens", "output_tokens"]]
    table = scores.merge(usage, on=keys, how="left", validate="one_to_one")
    return table[table["task_id"].isin(task_ids)].sort_values(["family", *keys])[BANK]


def export(config: Config, store: Store, manifest: pd.DataFrame, folder: Path = LIVE_RESULTS) -> list[Path]:
    """The tables of the store's gate. Answers that were asked again with more room go into a table of their own."""
    prefix, scores = PREFIX[store.gate], scores_table(config, store)
    again = scores["run"].isin([r.id for r in config.runs.values() if r.cut_off_in]).astype(bool)
    named = {f"{prefix}_spend": spend_table(config, store), f"{prefix}_plans": plans_table(store)}
    if store.gate not in SCORES_UNDER:
        # The table is always written whole from the stores, the earlier gate first. No row of it is ever edited.
        later = [scores_table(config, Store(g, store.root)) for g, under in SCORES_UNDER.items() if under == store.gate]
        named = {f"{prefix}_scores": pd.concat([scores[~again], *[x for x in later if len(x)]]), **named}
    if store.gate == "2A":
        named["pilot_bank"] = bank_table(manifest.loc[manifest["split"] == "cal", "task_id"].tolist())
    if again.any():
        named[f"{prefix}_token_limit"] = scores[again]
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, table in named.items():
        out = folder / f"{name}.csv"
        table.to_csv(out, index=False, float_format="%.10g", lineterminator="\n")
        written.append(out)
    return written
