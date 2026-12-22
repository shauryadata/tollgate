"""Two costs for every response, never mixed.

List cost is what a live request would cost at standard prices. It is the c_ij the optimizer uses.
Billed cost is what this run paid. A batch pays half of list.
"""

from __future__ import annotations

from tollgate.live.config import Config


def list_usd(config: Config, model: str, input_tokens: float, output_tokens: float) -> float:
    """Thinking tokens are already inside output_tokens, so they are not added again."""
    price = config.prices[model]
    if price.max_prompt_tokens is not None and input_tokens > price.max_prompt_tokens:
        raise ValueError(f"{model}: a prompt of {input_tokens:.0f} tokens is priced differently, see live.toml")
    return (input_tokens * price.input + output_tokens * price.output) / 1e6


def billed_usd(config: Config, model: str, input_tokens: float, output_tokens: float, *, batch: bool) -> float:
    return list_usd(config, model, input_tokens, output_tokens) * (config.batch_multiplier if batch else 1.0)
