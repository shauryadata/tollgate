"""Build the requests and responses tables from the saved files, and define the schema of all three tables.

The tables can always be rebuilt from the ledger, the request files, and the raw results, so they hold no
fact of their own except the grades. Response text is never copied here, only its length and hash.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from tollgate.live.config import BANK, Config
from tollgate.live.costs import read_usage, response_costs
from tollgate.live.ledger import ChunkState, Ledger, gates_in
from tollgate.live.store import Store

UTC_TIME = pa.timestamp("us", tz="UTC")


def _column(name: str, kind: pa.DataType, about: str, *, null: str | None = None) -> pa.Field:
    """`null` says when the column is empty. Without it the column never is."""
    return pa.field(name, kind, nullable=null is not None, metadata={"about": about, "null": null or ""})


NO_MESSAGE = "no message came back"
SCHEMAS = {
    "requests": pa.schema([
        _column("request_id", pa.string(),
                "Primary key. `custom_id` plus the attempt, such as `p1-haiku-off-000003-s0-a1`."),
        _column("custom_id", pa.string(), "The wanted answer: run, arm, task index, sample index. Retries share it."),
        _column("attempt", pa.int32(), "1 for the first try. Only failed requests are tried again."),
        _column("gate", pa.string(), "The project gate that paid for it."),
        _column("run", pa.string(), "The run in `configs/live.toml`, or `judge` for the judge check."),
        _column("arm", pa.string(), "The arm in `configs/live.toml`: a model at one effort level."),
        _column("family", pa.string(), "`mmlu_pro`, `livecodebench`, or `verdict` for a judge's verdict on an answer."),
        _column("task_id", pa.string(), "The bank's task id. Joins to `configs/live_manifest.csv` and to the bank. "
                "For a verdict, the `custom_id` of the answer that was judged."),
        _column("sample_index", pa.int32(), "0 for the first sample of a task on an arm, 1 for the repeat."),
        _column("prompt", pa.string(), "The wording. `bank` is the bank's own prompt, word for word. `answer_only` is "
                "this project's prompt for MMLU-Pro since Dec 23, 2026, whose template is in `configs/live.toml`. A "
                "verdict has `judge`. Answers to different wordings are never pooled."),
        _column("chunk_id", pa.string(), "The ledger chunk that carried the request."),
        _column("mode", pa.string(), "`batch`, `sync`, or `stream`."),
        _column("batch_id", pa.string(), "The Batch API's id.", null="the request was not in a batch"),
        _column("model", pa.string(), "The model id that was asked for."),
        _column("thinking", pa.string(), "`adaptive` or `disabled`."),
        _column("effort", pa.string(), "The effort level that was sent."),
        _column("max_tokens", pa.int32(), "The output limit that was sent. Thinking counts toward it."),
        _column("prompt_chars", pa.int32(), "Length of the prompt in characters."),
        _column("prompt_sha256", pa.string(), "SHA-256 of the prompt. For `bank`, the hash that the bank published. "
                "For `answer_only`, the hash in `configs/live_prompts.csv`."),
        _column("request_sha256", pa.string(), "SHA-256 of the whole request body, keys sorted."),
        _column("api_version", pa.string(), "The `anthropic-version` header."),
        _column("sent_at", UTC_TIME, "When the ledger recorded the intent to send, just before the call."),
    ]),
    "responses": pa.schema([
        _column("request_id", pa.string(), "Primary key. One row per request that has come to an end."),
        _column("status", pa.string(),
                "`succeeded`, `errored`, `expired`, `canceled`, or `lost` (sent, but the answer never arrived)."),
        _column("error_type", pa.string(), "The API's error type.", null="there was no error"),
        _column("message_id", pa.string(), "The API's message id.", null=NO_MESSAGE),
        _column("stop_reason", pa.string(), "Why the model stopped. `max_tokens` means it was cut off.",
                null=NO_MESSAGE),
        _column("refusal_category", pa.string(), "The API's category for a refusal.", null="it was not a refusal"),
        _column("input_tokens", pa.int32(), "Billed input tokens.", null=NO_MESSAGE),
        _column("output_tokens", pa.int32(), "Billed output tokens, thinking included.", null=NO_MESSAGE),
        _column("thinking_tokens", pa.int32(), "The part of `output_tokens` spent on thinking.",
                null="no message, or the API did not itemize it"),
        _column("cache_creation_tokens", pa.int32(), "Always 0 here. No request asks for caching.", null=NO_MESSAGE),
        _column("cache_read_tokens", pa.int32(), "Always 0 here.", null=NO_MESSAGE),
        _column("service_tier", pa.string(), "`batch` or `standard`.", null=NO_MESSAGE),
        _column("inference_geo", pa.string(), "Where the API says it ran.", null="the API did not say"),
        _column("list_cost_usd", pa.float64(), "Tokens times the standard price. The cost the optimizer uses.",
                null="the answer was lost"),
        _column("billed_cost_usd", pa.float64(), "What was paid. Half of the list cost in a batch, 0 for a failed "
                "request, and the most it could have cost for a lost one."),
        _column("text_chars", pa.int32(), "Length of the visible answer in characters.", null=NO_MESSAGE),
        _column("text_sha256", pa.string(), "SHA-256 of the visible answer. The text itself stays in the raw files.",
                null=NO_MESSAGE),
        _column("first_text_seconds", pa.float64(), "From sending the request to the first visible text.",
                null="not measured (only `stream` requests are)"),
        _column("total_seconds", pa.float64(), "From sending the request to the end of the answer.",
                null="not measured (batches are not)"),
        _column("recorded_at", UTC_TIME, "When the ledger recorded the cost."),
    ]),
    "grades": pa.schema([
        _column("request_id", pa.string(),
                "Primary key. One row per answer that was graded, the last attempt of each `custom_id`."),
        _column("grader", pa.string(), "`mcq` or `livecodebench`."),
        _column("grader_version", pa.string(), "Changes whenever the grader's behavior does."),
        _column("quality", pa.int32(), "1 if correct, else 0. A cut-off, refused, or failed answer is 0."),
        _column("parse_ok", pa.bool_(), "Whether an answer letter, or a code block, could be read from the text."),
        _column("parsed_answer", pa.string(), "The letter that was read.",
                null="a coding task, or nothing could be read"),
        _column("outcome", pa.string(), "`correct`, `wrong`, `unparsed`, `truncated`, `refused`, or `failed` (no "
                "answer after every attempt). Code can also be `time_limit`, `runtime_error`, or `grader_error`."),
        _column("graded_at", UTC_TIME, "When it was graded."),
    ]),
}


# The small tables in git: their files, what a row is, and the columns that no table above explains.
IN_GIT = [
    (("results/live/pilot_scores.csv", "results/live/eval_scores.csv", "results/live/eval_token_limit.csv"),
     "One row per answer that a run wanted, from its last attempt. `pilot` is Gate 2A and `eval` is Gate 2B. Gate 2C "
     "asked the same tasks with two more arms, so its answers are appended to `eval_scores.csv` with the same columns "
     "(runs `dsmoke`, `d0`, `d1`, `d2`). No row of Gate 2B changed. The third file holds the cut-off answers that "
     "were asked again with more room (run `c4`). They enter no other table.",
     {"attempts": "How many requests the answer took. Failed ones are not billed."}),
    (("results/live/pilot_spend.csv", "results/live/eval_spend.csv", "results/live/effort_spend.csv"),
     "One row per chunk that was sent. A chunk is one batch, or one single request. Each gate has a file of its own, "
     "because each has a cap of its own. `effort` is Gate 2C.",
     {"requests": "How many requests the chunk carried.", "projected_usd": "The expected cost, written to the ledger "
      "before sending.", "worst_case_usd": "The cost if every answer ran to `max_tokens`.",
      "billed_usd": "What the chunk cost.", "basis": "What the projected output tokens rest on."}),
    (("results/live/pilot_plans.csv", "results/live/eval_plans.csv", "results/live/effort_plans.csv"),
     "One row per run, arm, and family: what it was projected to cost just before its first request.",
     {"requests": "How many requests that is.", "usd": "The projected bill.", "basis": "What the projected output "
      "tokens rest on.", "time": "When it was projected."}),
    (("results/live/bank_scores.csv",),
     "One row per task in use and bank model. Our graders and the bank's own scores, side by side.",
     {"model_id": "The bank's name for the model.", "quality_ours": "The score under our graders. A cut-off answer "
      "is 0, as for Claude.", "quality_bank": "The score that the bank published.",
      "cut_off": "Whether the bank's answer stopped at its token limit.",
      "cost_usd": "What the bank's provider billed. Another kind of cost than a list price.",
      "cost_filled": "The bank has no bill for this answer, so the cost is the model's mean in the family."}),
    (("results/live/pilot_bank.csv",),
     "One row per calibration task and bank model, with the bank's own scores. Used by Gate 2A only.",
     {"model_id": "The bank's name for the model.", "cost_usd": "What the bank's provider billed."}),
    (("results/live/public_tests.csv",),
     "One row per coding answer of a probe arm (`haiku-med`, `haiku-high`) that the analysis reads: what the task's "
     "public tests say about its code. A signal for the escalation router of Gate 2C, never a grade. The hidden tests "
     "are not run for it.",
     {"public_tests": "How many public tests the task shows. Empty if the answer was not run. 0 for the one task "
      "that shows none: its answers are not run either.",
      "ran": "Whether the code was run. A cut-off or refused answer, or one without code, is not.",
      "all_passed": "Whether every public test passed.",
      "tests_passed": "How many public tests passed before the first one that failed. The grader stops there.",
      "share_passed": "`tests_passed` over `public_tests`. 0 if the code was not run.",
      "timed_out": "Whether the first failure was the 6-second limit."}),
    (("configs/live_manifest.csv",), "One row per task that a run may ask, fixed before any answer existed.",
     {"subset": "The MMLU-Pro category, or the coding difficulty.", "split": "`cal` or `eval`, as in the bank.",
      "order": "The task's place in its family and split. A run takes the first ones."}),
    (("configs/live_flags.csv",), "One row per task and fault, fixed before the task was asked in the "
     "evaluation.",
     {"flag": "The kind of fault.", "rule": "The rule that found it."}),
    (("configs/live_prompts.csv",), "One row per prompt that this project worded itself: the 4,128 MMLU-Pro tasks in "
     "use. Each was fixed before the first request with it.", {}),
]


def answer_text(message: dict) -> str:
    """The visible answer. Thinking blocks are never read."""
    return "".join(block["text"] for block in message["content"] if block["type"] == "text")


def request_id(custom_id: str, attempt: int) -> str:
    return f"{custom_id}-a{attempt}"


def _request_record(row: dict, gate: str, chunk: str, state: ChunkState) -> dict:
    names = ("custom_id", "attempt", "run", "arm", "family", "task_id", "sample_index", "model", "thinking", "effort",
             "max_tokens", "prompt_chars", "prompt_sha256", "request_sha256", "api_version")
    # Request lists from before Dec 23 do not name the wording, because there was only one per family.
    prompt = row.get("prompt") or ("judge" if row["family"] == "verdict" else BANK)
    return {**{n: row[n] for n in names}, "request_id": request_id(row["custom_id"], row["attempt"]), "gate": gate,
            "prompt": prompt, "chunk_id": chunk, "mode": state.estimate.mode, "batch_id": state.batch_id,
            "sent_at": datetime.fromisoformat(state.estimate.time)}


def _response_record(config: Config, row: dict, line: dict | None, state: ChunkState) -> dict:
    out = dict.fromkeys(SCHEMAS["responses"].names)
    out |= {"request_id": request_id(row["custom_id"], row["attempt"]),
            "recorded_at": datetime.fromisoformat(state.closed.time)}
    if line is None:
        return out | {"status": "lost", "billed_cost_usd": state.closed.usd}
    result = line["result"]
    out["status"] = result["type"]
    if result["type"] != "succeeded":
        error = result.get("error") or {}
        return out | {"error_type": (error.get("error") or error).get("type"), "list_cost_usd": 0.0,
                      "billed_cost_usd": 0.0}
    message, usage, text = result["message"], read_usage(result["message"]), answer_text(result["message"])
    list_cost, billed = response_costs(config, row["model"], message, batch=state.estimate.mode == "batch")
    client = line.get("client", {})
    return out | {
        "message_id": message["id"], "stop_reason": message["stop_reason"],
        "refusal_category": (message.get("stop_details") or {}).get("category"),
        **asdict(usage), "list_cost_usd": list_cost, "billed_cost_usd": billed, "text_chars": len(text),
        "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "first_text_seconds": client.get("first_text_seconds"), "total_seconds": client.get("total_seconds"),
    }


def build(config: Config, store: Store) -> dict[str, pd.DataFrame]:
    """Rebuild requests and responses from the files of every gate, write them, and return them."""
    requests, responses = [], []
    for gate in gates_in(store.ledger_file):
        files = Store(gate, store.root)
        for chunk, state in Ledger(store.ledger_file, gate, float("inf")).chunks.items():
            if state.closed and state.closed.kind == "void":
                continue
            rows = files.requests(chunk)
            requests += [_request_record(r, gate, chunk, state) for r in rows]
            if state.closed:
                lines = {x["custom_id"]: x for x in files.results(chunk)} if files.has_raw(chunk) else {}
                responses += [_response_record(config, r, lines.get(r["custom_id"]), state) for r in rows]
    return {"requests": write(store, "requests", requests), "responses": write(store, "responses", responses)}


def write(store: Store, name: str, rows: list[dict]) -> pd.DataFrame:
    """Write a table under its schema. A missing value in a required column is an error, not a null."""
    schema = SCHEMAS[name]
    table = pa.Table.from_pylist(rows, schema=schema)
    empty = [f.name for f in schema if not f.nullable and table[f.name].null_count]
    keys = table["request_id"].to_pylist()
    if empty or len(set(keys)) != len(keys):
        raise ValueError(f"{name}: missing values in {empty}" if empty else f"{name}: a request_id appears twice")
    out = table_file(store, name)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(f"{out.name}.{os.getpid()}.part")  # grading and a paid run may write at the same time
    pq.write_table(table, part, compression="zstd")
    os.replace(part, out)
    return table.to_pandas()


def table_file(store: Store, name: str) -> Path:
    return store.tables / f"{name}.parquet"


def read(store: Store, name: str) -> pd.DataFrame:
    file = table_file(store, name)
    return pq.read_table(file).to_pandas() if file.exists() else SCHEMAS[name].empty_table().to_pandas()


def read_rows(store: Store, name: str) -> list[dict]:
    """The table as plain rows. A missing value is None here, where pandas would say NaN."""
    file = table_file(store, name)
    return pq.read_table(file).to_pylist() if file.exists() else []


def schema_markdown() -> str:
    """docs/live/SCHEMA.md. Generated, so the page and the files cannot disagree."""
    about = {
        "requests": "One row per request that was sent, retries included. Requests the API refused are not here.",
        "responses": "One row per request that has come to an end, good or bad.",
        "grades": "One row per graded answer. `quality` is the score `q_ij` the optimizer uses.",
    }
    out = ["# Tables of the live runs", "",
           "Generated by `python -m tollgate.live schema`. Do not edit by hand.", "",
           "Three Parquet files in `data/live/tables/`. They are git-ignored. `requests` and `responses` are rebuilt "
           "from the spend ledger, the saved request lists, and the raw results. `request_id` joins all three.", "",
           "No table holds a prompt or an answer. Both stay in git-ignored files, matched by hash.", "",
           "Two costs are stored and never mixed. `list_cost_usd` is the cost `c_ij` in the optimizer. "
           "`billed_cost_usd` is what was paid, and it is the number the spending cap uses.", ""]
    for name, schema in SCHEMAS.items():
        out += [f"## `{name}`", "", about[name], "", "| Column | Type | Empty when | Meaning |", "|---|---|---|---|"]
        for f in schema:
            meta = {k.decode(): v.decode() for k, v in f.metadata.items()}
            out.append(f"| `{f.name}` | {f.type} | {meta['null'] or 'never'} | {meta['about']} |")
        out.append("")
    out += ["## Tables in git", "",
            "Small enough to commit, and without any text. The analysis is rebuilt from them alone. A column that is "
            "not explained here means the same as above.", ""]
    for files, row, columns in IN_GIT:
        out += [f"### {', '.join(f'`{f}`' for f in files)}", "", row, ""]
        out += ["| Column | Meaning |", "|---|---|", *(f"| `{c}` | {about} |" for c, about in columns.items()), ""]
    return "\n".join(out)
