"""One figure style for the deck.

Series hues are the first four Okabe-Ito colours. The first three pass every colour-vision check on white
for any pair (simulated protanopia and deuteranopia, lightness, chroma, contrast). The fourth sits close
to the third under deuteranopia, so it always comes with its own marker shape. Context marks (single
models, baselines) are gray, the grid and axes are hairlines, text is never drawn in a series colour.
Every figure is a 300 dpi PNG with a CSV of the plotted data beside it.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from tollgate.paths import FIGURES  # noqa: E402

SERIES = ("#0072B2", "#D55E00", "#009E73", "#CC79A7")
MARKERS = ("o", "s", "^", "D")
CONTEXT = "#8a8a8a"
INK, INK_2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
DPI = 300
WIDE, PAIR, TRIPLE = (8.0, 4.5), (11.0, 4.4), (13.0, 4.4)


def apply() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
        "font.size": 12, "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.titlepad": 10, "axes.labelsize": 12, "xtick.labelsize": 11, "ytick.labelsize": 11,
        "legend.fontsize": 11, "text.color": INK, "axes.labelcolor": INK_2, "xtick.color": INK_2,
        "ytick.color": INK_2, "axes.edgecolor": AXIS, "axes.linewidth": 0.8, "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.7,
        "grid.linestyle": "-", "axes.axisbelow": True, "lines.linewidth": 2.2, "lines.solid_capstyle": "round",
        "lines.solid_joinstyle": "round", "lines.markersize": 7, "legend.frameon": False,
        "legend.handlelength": 1.6, "figure.facecolor": "white", "axes.facecolor": "white",
        "savefig.dpi": DPI, "savefig.bbox": "tight", "savefig.pad_inches": 0.15, "xtick.major.size": 3,
        "ytick.major.size": 3, "xtick.minor.size": 0, "ytick.minor.size": 0, "svg.fonttype": "none",
    })


def figure(ncols: int = 1, size=WIDE, **kw):
    apply()
    return plt.subplots(1, ncols, figsize=size, layout="constrained", **kw)


def titles(fig) -> tuple[str, list[str]]:
    """The figure's title and its panel titles, as a reader sees them."""
    panels = [t for ax in fig.axes for t in (ax.get_title(loc=loc) for loc in ("left", "center", "right")) if t]
    return fig.get_suptitle(), panels


def save(fig, name: str, table: pd.DataFrame) -> Path:
    """Write the PNG and the CSV of its plotted data. The PNG keeps its titles (PNG keys Title and
    Description), so a test can check that they name the instance in the CSV's key columns."""
    out = FIGURES / f"{name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    title, panels = titles(fig)
    fig.savefig(out, metadata={"Software": None, "Title": title, "Description": "\n".join(panels)})
    table.to_csv(FIGURES / f"{name}.csv", index=False)
    plt.close(fig)
    return out


def percent_axis(ax, axis: str = "y", decimals: int = 0) -> None:
    fmt = FuncFormatter(lambda v, _: f"{100 * v:.{decimals}f}%")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def dollars_axis(ax, axis: str = "x") -> None:
    def fmt(v, _):
        return f"${v:.5f}".rstrip("0").rstrip(".") if v < 0.001 else f"${v:.3f}".rstrip("0").rstrip(".")
    (ax.xaxis if axis == "x" else ax.yaxis).set_major_formatter(FuncFormatter(fmt))


def note(ax, x, y, text: str, **kw) -> None:
    """A direct label in secondary ink (never in a series colour)."""
    kw = {"fontsize": 10.5, "color": INK_2, "va": "center"} | kw
    ax.annotate(text, (x, y), **kw)


def dot(ax, x, y, color: str, marker: str = "o", size: float = 52, filled: bool = True, zorder: int = 4, **kw):
    """A marker with a white ring, so it stays legible where it crosses a line."""
    face = color if filled else "white"
    return ax.scatter(x, y, s=size, marker=marker, facecolor=face, edgecolor=color if not filled else "white",
                      linewidth=1.6 if not filled else 1.2, zorder=zorder, **kw)
