"""Compare what the docs say, what configs/live.toml says, and what the API did.

Each run of single requests has a file of its own: results/live/api_check.json for Gate 2A, api_check_2b.json for the
new arm of Gate 2B, api_check_2b_probe.json for the probe after the refusals of Dec 23, and api_check_2c.json for the
two Opus arms of Gate 2C. Run it before the single requests for the prices, and after them for the accounting. Needs
the free preflight report and the raw answers, both under data/live, and one public page: the pricing page. It sends
nothing to the API and needs no key.
"""

import urllib.request
from datetime import UTC, datetime

import pandas as pd

from tollgate.live.config import load_config
from tollgate.live.ledger import Ledger
from tollgate.live.preflight import load_report
from tollgate.live.pricing_page import read_prices
from tollgate.live.store import Store
from tollgate.results import Run

PAGE = "https://platform.claude.com/docs/en/about-claude/pricing.md"
# The single requests of the active gate and their file. Earlier: smoke and bsmoke, whose files are finished.
RUNS = {"2B": ("cprobe", "live/api_check_2b_probe"), "2C": ("dsmoke", "live/api_check_2c")}
NAMES = {"claude-haiku-5-5": "Claude Haiku 5.5", "claude-sonnet-5-6": "Claude Sonnet 5.6",
         "claude-opus-5-6": "Claude Opus 5.6"}


def prices(config) -> dict:
    request = urllib.request.Request(PAGE, headers={"User-Agent": "python"})
    page = urllib.request.urlopen(request, timeout=30).read().decode()
    out = {"source": PAGE, "read_utc": datetime.now(UTC).isoformat(timespec="seconds"), "models": {}}
    for model, name in NAMES.items():
        ours, half = config.prices[model], config.batch_multiplier
        expected = {"input": ours.input, "output": ours.output,
                    "batch_input": ours.input * half, "batch_output": ours.output * half}
        found = read_prices(page, name)
        out["models"][model] = {"page": found, "live_toml": expected, "equal": found == expected}
    return out


def smoke(config, store: Store, report: dict, run: str) -> list[dict]:
    """One row per smoke request: usage as returned, the cost worked out again by hand, and the ledger's cost."""
    counted = {(c["arm"], c["task_id"]): c["tokens"] for c in report["token_counts"]}
    rows = []
    for chunk, state in Ledger(store.ledger_file, store.gate, config.cap(store.gate)).chunks.items():
        if state.estimate.run != run or state.closed is None or state.closed.kind == "void":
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
            "text_blocks": blocks.count("text"),
            "cost_by_hand_usd": by_hand, "ledger_usd": state.closed.usd})
    return rows


def main() -> None:
    run = Run(__file__)
    config, report = load_config(), load_report()
    name, out = RUNS[config.caps["gate"]]
    page = prices(config)
    rows = smoke(config, Store(config.caps["gate"]), report, name)
    t = pd.DataFrame(rows)
    checks = {"models_accept_every_arm": not report["problems"],
              "prices_equal_the_page": all(m["equal"] for m in page["models"].values())}
    if len(t):
        off = t["arm"].map(lambda a: config.arms[a].thinking == "disabled")
        gap = (t["count_tokens_said"] - t["input_tokens"]).abs() / t["input_tokens"]
        checks |= {
            "every_arm_answered": set(t["arm"]) == set(config.runs[name].arms),
            "no_thinking_when_disabled": bool((t.loc[off, "thinking_tokens"].fillna(0) == 0).all()),
            "cache_fields_are_zero": bool((t["cache_tokens"] == 0).all()),
            "count_tokens_within_5_percent": bool((gap <= 0.05).all()),
            "ledger_equals_usage": bool(((t["ledger_usd"] - t["cost_by_hand_usd"]).abs() < 1e-9).all()),
        }
        print(t.drop(columns=["task_id", "service_tier"]).to_string(index=False))
        print(f"largest gap between count_tokens and the bill: {gap.max():.2%}, total ${t['ledger_usd'].sum():.4f}")
    for check, ok in checks.items():
        print(f"{'ok  ' if ok else 'FAIL'} {check}")
    run.write(out, {
        "api_version": report["api_version"], "preflight_utc": report["checked_at"], "all_ok": all(checks.values()),
        "checks": checks, "models": report["models"], "prices": page, "smoke": rows,
        "largest_count_tokens_gap": float(gap.max()) if len(t) else None})
    if not all(checks.values()):
        raise SystemExit("a check failed: stop before spending")


if __name__ == "__main__":
    main()
