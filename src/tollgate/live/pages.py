"""Write values from the results files into markdown tables that say where each value comes from.

Nothing here computes a result. A table row names a file and a key, and the value is looked up. So a page cannot
drift from the results without a test noticing.
"""

from __future__ import annotations

import math
import re

from tollgate import results


def pct(v, d=1):
    return f"{100 * v:.{d}f}%"


def pct2(v):
    return pct(v, 2)


def with_interval(v):
    return f"{pct(v['share'])} [{pct(v['low'])}, {pct(v['high'])}]"


def rate(v):
    return f"{pct(v['share'])} ({v['count']} of {v['of']})"


def usd(v):
    if not v:
        return "$0"
    return f"${v:,.{max(2 - math.floor(math.log10(abs(v))), 0)}f}"


def cents(v):
    return f"${v:,.2f}"


def exact_usd(v):
    return f"${v:.4f}"


def integer(v):
    return f"{v:,.0f}"


def seconds(v):
    return f"{v:.1f} s"


def yes(v):
    return "yes" if v else "no"


def text(v):
    return str(v)


def value(file: str, key: str, fmt) -> str:
    try:
        found = results.lookup(file, key)
    except (KeyError, FileNotFoundError):
        return "not measured"
    return "not measured" if found is None else fmt(found)


def grid(columns: list[str], rows: list[tuple], corner: str = "") -> list[str]:
    """One row per quantity, one column per arm or model. `<id>` in the key stands for the column's name."""
    out = [f"| {corner} | " + " | ".join(columns) + " | Source |", "|---" * (len(columns) + 2) + "|"]
    for label, file, key, fmt in rows:
        cells = [value(file, key.replace("<id>", c), fmt) for c in columns]
        out.append(f"| {label} | " + " | ".join(cells) + f" | `{file}` `{key}` |")
    return out


def listing(rows: list[tuple]) -> list[str]:
    out = ["| Number | Value | Source |", "|---|---|---|"]
    return out + [f"| {label} | {value(file, key, fmt)} | `{file}` `{key}` |" for label, file, key, fmt in rows]


def fill(report: str, name: str, body: list[str]) -> str:
    """Replace what sits between the report's <!-- name start --> and <!-- name end --> markers."""
    block = re.compile(rf"(<!-- {name} start -->).*?(<!-- {name} end -->)", re.S)
    if not block.search(report):
        raise ValueError(f"the report has no markers for {name}")
    return block.sub(lambda m: f"{m.group(1)}\n" + "\n".join(body) + f"\n{m.group(2)}", report)


def without_source(lines: list[str]) -> list[str]:
    return [line.rsplit(" | ", 1)[0] + " |" if i != 1 else line.rsplit("|---", 1)[0] + "|"
            for i, line in enumerate(lines)]
