"""An in-memory stand-in for the Anthropic API, placed under the real SDK.

The SDK builds real HTTP requests and this answers them, so tests see the exact bodies and headers that
would go out. It keeps its own bill, which the tests compare with the ledger.
"""

import json
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import httpx2
import pandas as pd

from tollgate.live.api import Api
from tollgate.live.config import load_config
from tollgate.live.keys import Secret
from tollgate.live.ledger import Ledger
from tollgate.live.runner import Runner, measured_elsewhere
from tollgate.live.store import Store

KEY = "key-used-only-in-tests"
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.0, 10.0), "claude-opus-5-6": (4.0, 20.0)}


def perfect_judge(prompt):
    """The right verdict on the fake answer, which always ends on (B)."""
    return {"final_letter": "B", "matches": prompt.endswith("Reference letter: B\n")}


class FakeAnthropic:
    def __init__(self):
        self.batches: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.headers: list[httpx2.Headers] = []
        self.bodies: list[dict] = []
        self.counted: list[dict] = []
        self.billed = 0.0
        self.polls_needed = 1
        self.clock = datetime(2026, 12, 22, 20, 0, tzinfo=UTC)
        self.outcome = lambda custom_id, params: "succeeded"
        self.output_tokens = lambda params: 100
        self.stop_reason = lambda params: "end_turn"
        self.verdict = perfect_judge
        self.lose_next_create = None  # "after" makes the batch and drops the answer, "before" drops the request
        self.create_status = None
        self.offline = 0
        self.unsupported = set()  # (model, thinking type or effort level)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        path, method = request.url.path, request.method
        self.calls.append((method, path))
        self.headers.append(request.headers)
        assert request.url.host == "api.anthropic.com", f"a request went to {request.url.host}"
        body = json.loads(request.content) if request.content else None
        if self.offline and method == "GET":
            self.offline -= 1
            raise httpx2.ConnectError("offline", request=request)
        if path == "/v1/messages/batches" and method == "POST":
            return self._create_batch(body, request)
        if path == "/v1/messages/batches":
            newest = sorted(self.batches.values(), key=lambda b: b["public"]["created_at"], reverse=True)
            return httpx2.Response(200, json={"data": [b["public"] for b in newest], "has_more": False,
                                              "first_id": None, "last_id": None})
        if path.startswith("/v1/messages/batches/") and path.endswith("/results"):
            return httpx2.Response(200, content=self.batches[path.split("/")[-2]]["results"])
        if path.startswith("/v1/messages/batches/"):
            return httpx2.Response(200, json=self._poll(path.split("/")[-1]))
        if path == "/v1/messages/count_tokens":
            assert "max_tokens" not in body
            self.counted.append(body)
            return httpx2.Response(200, json={"input_tokens": len(body["messages"][0]["content"]) // 3})
        if path.startswith("/v1/models/"):
            return httpx2.Response(200, json=self._model(path.split("/")[-1]))
        if path == "/v1/messages":
            self.bodies.append(body)
            message = self.message(body, tier="standard")
            return self._sse(message) if body.get("stream") else httpx2.Response(200, json=message)
        raise AssertionError(f"unexpected call {method} {path}")

    def _model(self, model):
        def supported(*names):
            return {n: {"supported": (model, n) not in self.unsupported} for n in names}

        return {"id": model, "type": "model", "display_name": model, "created_at": "2026-12-01T00:00:00Z",
                "max_tokens": 128000, "max_input_tokens": 1000000, "capabilities": {
                    "batch": {"supported": True},
                    "thinking": {"supported": True, "types": supported("adaptive", "disabled")},
                    "effort": {"supported": True, **supported("low", "medium", "high", "xhigh", "max")}}}

    def message(self, params, tier):
        tokens_in, tokens_out = len(params["messages"][0]["content"]) // 3, self.output_tokens(params)
        price = PRICES[params["model"]]
        self.billed += (tokens_in * price[0] + tokens_out * price[1]) / 1e6 * (0.5 if tier == "batch" else 1)
        thinking = 0 if params.get("thinking") == {"type": "disabled"} else tokens_out // 2
        text = "So the answer is (B)."
        if "format" in params["output_config"]:
            text = json.dumps(self.verdict(params["messages"][0]["content"]))
        content = [{"type": "text", "text": text}]
        if thinking:
            content.insert(0, {"type": "thinking", "thinking": "", "signature": "x"})
        return {"id": f"msg_{len(self.calls)}_{tokens_in}", "type": "message", "role": "assistant",
                "model": params["model"], "content": content, "stop_reason": self.stop_reason(params),
                "stop_sequence": None,
                "usage": {"input_tokens": tokens_in, "output_tokens": tokens_out, "cache_creation_input_tokens": 0,
                          "cache_read_input_tokens": 0, "service_tier": tier, "inference_geo": "global",
                          "output_tokens_details": {"thinking_tokens": thinking}}}

    def _create_batch(self, body, request):
        if self.create_status:
            status, self.create_status = self.create_status, None
            return httpx2.Response(status, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                            "message": "made to fail"}})
        lose, self.lose_next_create = self.lose_next_create, None
        if lose == "before":
            raise httpx2.ReadTimeout("lost before arriving", request=request)
        self.clock += timedelta(seconds=30)
        batch_id = f"msgbatch_{len(self.batches):04d}"
        self.batches[batch_id] = {"requests": body["requests"], "polls": 0, "public": {
            "id": batch_id, "type": "message_batch", "processing_status": "in_progress", "archived_at": None,
            "cancel_initiated_at": None, "created_at": self.clock.isoformat(), "ended_at": None, "results_url": None,
            "expires_at": (self.clock + timedelta(hours=24)).isoformat(),
            "request_counts": {"processing": len(body["requests"]), "succeeded": 0, "errored": 0, "canceled": 0,
                               "expired": 0}}}
        if lose == "after":
            raise httpx2.ReadTimeout("made, but the answer was lost", request=request)
        return httpx2.Response(200, json=self.batches[batch_id]["public"])

    def _poll(self, batch_id):
        batch = self.batches[batch_id]
        batch["polls"] += 1
        public = batch["public"]
        if batch["polls"] >= self.polls_needed and public["processing_status"] != "ended":
            lines, counts = [], dict.fromkeys(public["request_counts"], 0)
            for r in batch["requests"]:
                kind = self.outcome(r["custom_id"], r["params"])
                result = {"type": kind.split(":")[0]}
                if kind == "succeeded":
                    result["message"] = self.message(r["params"], tier="batch")
                elif result["type"] == "errored":
                    detail = {"type": kind.split(":")[1], "message": "made to fail"}
                    result["error"] = {"type": "error", "error": detail}
                counts[result["type"]] += 1
                lines.append(json.dumps({"custom_id": r["custom_id"], "result": result}))
            random.Random(0).shuffle(lines)
            batch["results"] = "\n".join(lines).encode() + b"\n"
            public.update(processing_status="ended", request_counts=counts, ended_at=self.clock.isoformat(),
                          results_url=f"https://api.anthropic.com/v1/messages/batches/{batch_id}/results")
        return public

    def _sse(self, message):
        start = {**message, "content": [], "stop_reason": None, "usage": {**message["usage"], "output_tokens": 1}}
        events = [{"type": "message_start", "message": start}]
        for i, block in enumerate(message["content"]):
            empty = {**block, "text": ""} if block["type"] == "text" else {**block, "signature": ""}
            events.append({"type": "content_block_start", "index": i, "content_block": empty})
            delta = ({"type": "text_delta", "text": block["text"]} if block["type"] == "text"
                     else {"type": "signature_delta", "signature": "x"})
            events.append({"type": "content_block_delta", "index": i, "delta": delta})
            events.append({"type": "content_block_stop", "index": i})
        events.append({"type": "message_delta", "delta": {"stop_reason": message["stop_reason"], "stop_sequence": None},
                       "usage": message["usage"]})
        events.append({"type": "message_stop"})
        text = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=text.encode())

    def sent_ids(self):
        return [r["custom_id"] for b in self.batches.values() for r in b["requests"]]


SUBSETS = {"mmlu_pro": ("biology", "chemistry", "computer science", "economics", "health", "law", "math", "philosophy",
                        "physics", "psychology", "history"), "livecodebench": ("easy", "medium", "hard")}


def manifest(mmlu=128, code=88, split="cal", name="", subsets=None):
    rows = [{"task_id": f"{family}:{name}{i}", "family": family, "split": split, "order": i, "prompt_sha256": "0" * 64,
             "subset": subsets[family][i % len(subsets[family])] if subsets else "s"}
            for family, n in (("mmlu_pro", mmlu), ("livecodebench", code)) for i in range(n)]
    return pd.DataFrame(rows).assign(task_index=range(len(rows)))


def before_dec_23(config):
    """The settings under which the old runs were sent: no run closed, no arm retired, and no forbidden wording."""
    return replace(config, never_again={}, arms={k: replace(a, retired=None) for k, a in config.arms.items()},
                   runs={k: replace(r, closed=None) for k, r in config.runs.items()})


def during_gate_2b(config):
    """The caps and the runs while Gate 2B was the active gate. Gate 2C has finished it."""
    caps = {**config.caps, "gate": "2B", "usd": config.caps["finished"]["2B"],
            "finished": {g: usd for g, usd in config.caps["finished"].items() if g != "2B"}}
    return replace(config, caps=caps, runs={k: r for k, r in config.runs.items() if r.gate in ("2A", "2B")})


def small_gate_2c(config, tasks=(30, 21), block=(8, 6), again=(5, 3)):
    """Gate 2C with its real arms and rules, on as few tasks as `small_gate_2b`."""
    names = ("mmlu_pro", "livecodebench")
    runs = {**config.runs, "d1": replace(config.runs["d1"], tasks=dict(zip(names, tasks, strict=True)),
                                         block=dict(zip(names, block, strict=True))),
            "d2": replace(config.runs["d2"], tasks=dict(zip(names, again, strict=True)))}
    return replace(config, runs=runs)


def small_gate_2b(config, tasks=(30, 21), block=(8, 6), again=(5, 3)):
    """Gate 2B with its real arms and rules, on few tasks. The last block of coding takes the three that are left.

    As in the real gate, b1 holds the first block, and c1 does not buy its coding answers again.
    """
    names = ("mmlu_pro", "livecodebench")
    runs = {**config.runs, "b1": replace(config.runs["b1"], tasks=dict(zip(names, block, strict=True))),
            "c1": replace(config.runs["c1"], tasks=dict(zip(names, tasks, strict=True)),
                          block=dict(zip(names, block, strict=True))),
            "c2": replace(config.runs["c2"], tasks=dict(zip(names, again, strict=True)))}
    return replace(config, runs=runs)


class Bench:
    """A runner on a temporary folder, with the fake API and a clock that does not wait."""

    def __init__(self, folder, cap=25.0, gate="2A", old=None):
        """`old` sends the closed runs too, as they were sent before Dec 23. All of Gate 2A is old."""
        self.folder, self.cap, self.server, self.said, self.slept = folder, cap, FakeAnthropic(), [], []
        self.gate, self.config = gate, load_config()
        self.manifest = manifest()
        if gate in ("2B", "2C"):
            self.config = small_gate_2b(during_gate_2b(self.config)) if gate == "2B" else small_gate_2c(self.config)
            both = pd.concat([manifest(subsets=SUBSETS), manifest(40, 30, "eval", "e", SUBSETS)], ignore_index=True)
            self.manifest = both.assign(task_index=range(len(both)))
        if gate == "2A" if old is None else old:
            self.config = before_dec_23(self.config)
        tasks = self.manifest["task_id"]
        self.prompts = {"bank": {t: f"Question about {t}? " + "x" * 300 for t in tasks},
                        "answer_only": {t: f"Short question about {t}? " + "y" * 90 for t in tasks if "mmlu" in t}}

    def api(self):
        client = httpx2.Client(transport=httpx2.MockTransport(self.server))
        return Api(Secret(KEY), self.config, http_client=client)

    def runner(self):
        """A fresh process: everything it knows comes from the files."""
        store = Store(self.gate, self.folder)
        ledger = Ledger(store.ledger_file, self.gate, self.cap, now=lambda: self.server.clock)
        return Runner(self.config, self.api(), ledger, store, self.manifest, self.prompts,
                      measured_before=measured_elsewhere(self.config, store), sleep=self.slept.append,
                      say=self.said.append)
