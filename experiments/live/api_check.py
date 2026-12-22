"""Compare what the docs say, what configs/live.toml says, and what the API did. Writes results/live/api_check.json.

Needs the free preflight report and the smoke test's raw answers, both under data/live, and one public page:
the pricing page. It sends nothing to the API and needs no key.
"""

import re
import urllib.request
from datetime import UTC, datetime

import pandas as pd

from tollgate.live.config import load_config
from tollgate.live.ledger import Ledger
from tollgate.live.preflight import load_report
from tollgate.live.store import Store
from tollgate.results import Run

PAGE = "https://platform.claude.com/docs/en/about-claude/pricing.md"
NAMES = {"claude-haiku-5-5": "Claude Haiku 5.5", "claude-sonnet-5-6": "Claude Sonnet 5.6",
         "claude-opus-5-6": "Claude Opus 5.6"}


def price_rows(page: str, name: str) -> list[list[float]]:
    """Every dollar figure in each table row of the pricing page that starts with this model's name."""
    rows = [line for line in page.splitlines() if re.match(rf"\|\s*\**\[?{re.escape(name)}\b", line)]
    return [[float(x) for x in re.findall(r"\$([0-9]+(?:\.[0-9]+)?)", row)] for row in rows]


def prices(config) -> dict:
    request = urllib.request.Request(PAGE, headers={"User-Agent": "python"})
    page = urllib.request.urlopen(request, timeout=30).read().decode()
    out = {"source": PAGE, "read_utc": datetime.now(UTC).isoformat(timespec="seconds"), "models": {}}
    for model, name in NAMES.items():
        rows = price_rows(page, name)
        standard, batch = rows[0], next(r for r in rows if len(r) == 2)
        ours, half = config.prices[model], config.batch_multiplier
        expected = [ours.input, ours.output, ours.input * half, ours.output * half]
        out["models"][model] = {
            "page_input": standard[0], "page_output": standard[-1], "page_batch_input": batch[0],
            "page_batch_output": batch[1], "live_toml_input": ours.input, "live_toml_output": ours.output,
            "equal": [standard[0], standard[-1], *batch] == expected}
    return out


def smoke(config, store: Store, report: dict) -> list[dict]:
    """One row per smoke request: usage as returned, the cost worked out again by hand, and the ledger's cost."""
    counted = {(c["arm"], c["task_id"]): c["tokens"] for c in report["token_counts"]}
    rows = []
    for chunk, state in Ledger(store.ledger_file, store.gate, config.caps["usd"]).chunks.items():
        if state.estimate.run != "smoke" or state.closed is None or state.closed.kind == "void":
            continue
        request, = store.requests(chunk)
        line, = store.results(chunk)
        message = line["result"]["message"]
        usage, price = message["usage"], config.prices[request["model"]]
        by_hand = (usage["input_tokens"] * price.input + usage["output_tokens"] * price.output) / 1e6
        blocks = [b["type"] for b in message["content"]]
        cached = (usage.get("cache_creation_input_tokens") or 0) + (usage.get("cache_read_input_tokens") or 0)
        rows.append({
            "arm": request["arm"], "family": request["family"], "task_id": request["task_id"],
            "stop_reason": message["stop_reason"], "service_tier": usage.get("service_tier"),
            "input_tokens": usage["input_tokens"],
            "count_tokens_said": counted.get((request["arm"], request["task_id"])),
            "output_tokens": usage["output_tokens"],
            "thinking_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens"),
            "cache_tokens": cached,
            "text_blocks": blocks.count("text"), "thinking_blocks": blocks.count("thinking"),
            "cost_by_hand_usd": by_hand, "ledger_usd": state.closed.usd})
    return rows


def main() -> None:
    run = Run(__file__)
    config, report = load_config(), load_report()
    page = prices(config)
    rows = smoke(config, Store(config.caps["gate"]), report)
    t = pd.DataFrame(rows)
    checks = {"models_accept_every_arm": not report["problems"],
              "prices_equal_the_page": all(m["equal"] for m in page["models"].values())}
    if len(t):
        off = t["arm"].map(lambda a: config.arms[a].thinking == "disabled")
        gap = (t["count_tokens_said"] - t["input_tokens"]).abs() / t["input_tokens"]
        checks |= {
            "every_arm_answered": set(t["arm"]) == set(config.arms),
            "no_thinking_when_disabled": bool((t.loc[off, "thinking_tokens"].fillna(0) == 0).all()),
            "cache_fields_are_zero": bool((t["cache_tokens"] == 0).all()),
            "count_tokens_within_5_percent": bool((gap <= 0.05).all()),
            "ledger_equals_usage": bool(((t["ledger_usd"] - t["cost_by_hand_usd"]).abs() < 1e-9).all()),
        }
        print(t.drop(columns=["task_id", "service_tier"]).to_string(index=False))
        print(f"largest gap between count_tokens and the bill: {gap.max():.2%}, total ${t['ledger_usd'].sum():.4f}")
    for name, ok in checks.items():
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    run.write("live/api_check", {
        "api_version": report["api_version"], "preflight_utc": report["checked_at"], "all_ok": all(checks.values()),
        "checks": checks, "models": report["models"], "prices": page, "smoke": rows,
        "largest_count_tokens_gap": float(gap.max()) if len(t) else None})


if __name__ == "__main__":
    main()
