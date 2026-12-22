"""Two costs for every response, never mixed.

List cost is what a live request would cost at standard prices. It is the c_ij the optimizer uses.
Billed cost is what this run paid. A batch pays half of list.
"""

from __future__ import annotations

from dataclasses import dataclass

from tollgate.live.config import Config


def list_usd(config: Config, model: str, input_tokens: float, output_tokens: float) -> float:
    """Thinking tokens are already inside output_tokens, so they are not added again."""
    price = config.prices[model]
    if price.max_prompt_tokens is not None and input_tokens > price.max_prompt_tokens:
        raise ValueError(f"{model}: a prompt of {input_tokens:.0f} tokens is priced differently, see live.toml")
    return (input_tokens * price.input + output_tokens * price.output) / 1e6


def billed_usd(config: Config, model: str, input_tokens: float, output_tokens: float, *, batch: bool) -> float:
    return list_usd(config, model, input_tokens, output_tokens) * (config.batch_multiplier if batch else 1.0)


class AccountingError(RuntimeError):
    """A response was billed in a way that live.toml does not price."""


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    thinking_tokens: int | None  # None when the API did not itemize it
    cache_creation_tokens: int
    cache_read_tokens: int
    service_tier: str | None
    inference_geo: str | None


def read_usage(message: dict) -> Usage:
    u = message["usage"]
    return Usage(
        input_tokens=u["input_tokens"], output_tokens=u["output_tokens"],
        thinking_tokens=(u.get("output_tokens_details") or {}).get("thinking_tokens"),
        cache_creation_tokens=u.get("cache_creation_input_tokens") or 0,
        cache_read_tokens=u.get("cache_read_input_tokens") or 0,
        service_tier=u.get("service_tier"), inference_geo=u.get("inference_geo"),
    )


def response_costs(config: Config, model: str, message: dict, *, batch: bool) -> tuple[float, float]:
    """(list cost, billed cost) of one response, from its own usage fields."""
    u = read_usage(message)
    if u.cache_creation_tokens or u.cache_read_tokens:
        raise AccountingError(f"{message['id']}: cache tokens were billed, but no request asks for caching")
    if u.inference_geo == "us":
        raise AccountingError(f"{message['id']}: US-only inference costs 1.1 times the prices in live.toml")
    return (list_usd(config, model, u.input_tokens, u.output_tokens),
            billed_usd(config, model, u.input_tokens, u.output_tokens, batch=batch))
