import pytest

from tollgate.live.pricing_page import read_prices

# Made-up models and prices in the page's real layout. The fast mode table sits above the batch table and has the
# same two columns, which once made the check read fast mode prices as batch prices.
PAGE = """# Pricing
## Model pricing
| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Claude Test 7.5 | $6 / MTok | $7.50 / MTok | $12 / MTok | $0.30 / MTok<sup>2</sup> | $30 / MTok |
| Claude Test 7 | $11 / MTok | $12 / MTok | $13 / MTok | $14 / MTok | $15 / MTok |
| Claude Mini 7 (for prompts up to 100,000 tokens) | $0.60 / MTok | $7 / MTok | $8 / MTok | $0.06 / MTok | $3 / MTok |
| Claude Mini 7 (for prompts over 100,000 tokens) | $3 / MTok | $4 / MTok | $5 / MTok | $0.30 / MTok | $15 / MTok |
## Feature-specific pricing
### Fast mode pricing
| Model | Input | Output |
| Claude Test 7.5 | $12 USD / MTok | $60 USD / MTok |
### Batch processing
| Model | Batch input | Batch output |
| Claude Test 7.5 | $3 / MTok | $15 / MTok |
| Claude Mini 7 (for prompts up to 100,000 tokens) | $0.30 / MTok | $1.50 / MTok |
| Claude Mini 7 (for prompts over 100,000 tokens) | $1.50 / MTok | $7.50 / MTok |
### Long context pricing
"""


def test_batch_prices_do_not_come_from_the_fast_mode_table():
    assert read_prices(PAGE, "Claude Test 7.5") == {"input": 6, "output": 30, "batch_input": 3, "batch_output": 15}


def test_the_row_for_short_prompts_is_used():
    assert read_prices(PAGE, "Claude Mini 7") == {
        "input": 0.6, "output": 3, "batch_input": 0.3, "batch_output": 1.5}


def test_a_shorter_name_does_not_match_a_longer_one():
    with pytest.raises(ValueError, match="Claude Test 7 "):  # in the first table, but it has no batch row
        read_prices(PAGE, "Claude Test 7")


def test_a_page_that_changed_shape_is_an_error_and_not_a_price():
    with pytest.raises(ValueError, match="expected 5 prices"):
        read_prices(PAGE.replace("$12 / MTok | $0.30", "n/a | $0.30"), "Claude Test 7.5")
    with pytest.raises(ValueError):
        read_prices(PAGE.replace("## Model pricing", "## Prices"), "Claude Test 7.5")
