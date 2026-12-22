"""Read model prices from the public pricing page, to check configs/live.toml against it."""

import re


def section(page: str, heading: str) -> list[str]:
    """The lines under a markdown heading, down to the next heading of the same or a higher level."""
    lines = page.splitlines()
    start = lines.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    end = next((i for i in range(start + 1, len(lines)) if re.match(rf"#{{1,{level}}} ", lines[i])), len(lines))
    return lines[start + 1:end]


def figures(lines: list[str], name: str, count: int) -> list[float]:
    """The dollar figures in the first table row for this model. A row of another shape means the page changed."""
    row = next((line for line in lines if re.match(rf"\|\s*{re.escape(name)}(?![\w.])", line)), None)
    found = [float(x) for x in re.findall(r"\$([0-9]+(?:\.[0-9]+)?)", row or "")]
    if len(found) != count:
        raise ValueError(f"expected {count} prices for {name} on the pricing page, found {found}")
    return found


def read_prices(page: str, name: str) -> dict[str, float]:
    """Standard and batch prices. Each table is read under its own heading, because fast mode has one like batch."""
    standard = figures(section(page, "## Model pricing"), name, 5)
    batch = figures(section(page, "### Batch processing"), name, 2)
    return {"input": standard[0], "output": standard[-1], "batch_input": batch[0], "batch_output": batch[1]}
