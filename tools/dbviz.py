"""Shared style and drawing helpers for the figures in the notes.

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    from dbviz import C, arrow, box, canvas, save, sessions, use_style

    use_style()
    fig, ax = plt.subplots()
    ax.plot(x, y, color=C.blue, label="with the index")
    save(fig, __file__, "times")   # figures/<folder>/<note>.py -> assets/<folder>/<note>_times.svg

Colour roles stay the same everywhere, so a reader learns them once:
blue = session A, the data or the first thing compared; orange = session B or the second thing;
aqua = a third, violet = a fourth; red = error, waiting, loss or conflict; green = committed or safe;
gray = background, old versions and references.
"""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap


class C:
    blue = "#257de0"
    orange = "#f47230"
    aqua = "#00b894"
    yellow = "#f2a600"
    violet = "#6a4ce2"
    green = "#008a17"
    red = "#ec4647"
    ink = "#191919"
    gray = "#666666"
    light = "#d9d9d9"


# One-hue ramp for contours, heatmaps and iteration order (light = small/early).
BLUES = LinearSegmentedColormap.from_list(
    "dbviz_blues", ["#eef6ff", "#9dc8f7", "#338ced", "#1757ac", "#0e3d7e"]
)
# Diverging map for signed quantities; use it with symmetric limits.
DIVERGING = LinearSegmentedColormap.from_list(
    "dbviz_diverging", ["#1757ac", "#84b9f3", "#f0f0f0", "#f3a09f", "#c02b2c"]
)


def use_style():
    mpl.rcParams.update(
        {
            "figure.figsize": (7.2, 4.4),
            "figure.dpi": 100,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "font.size": 11,
            "axes.titlesize": 12.5,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlepad": 10,
            "axes.labelcolor": C.gray,
            "axes.edgecolor": "#b5b5b5",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.axisbelow": True,
            "axes.prop_cycle": mpl.cycler(color=[C.blue, C.orange, C.aqua, C.violet, C.red, C.gray]),
            "grid.color": "#ebebeb",
            "grid.linewidth": 0.8,
            "xtick.color": C.gray,
            "ytick.color": C.gray,
            "lines.linewidth": 2,
            "lines.markersize": 7,
            "legend.frameon": False,
            "mathtext.fontset": "cm",
            # Outlined text renders identically on GitHub, the website and in print.
            "svg.fonttype": "path",
            "svg.hashsalt": "databases-notes",
        }
    )


def save(fig, script, name):
    """Save the figure as assets/<folder>/<script name>_<name>.svg and close it."""
    script = Path(script).resolve()
    root = Path(__file__).resolve().parent.parent
    out = root / "assets" / script.parent.name / f"{script.stem}_{name}.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)
    return out


def tint(color, share=0.14):
    """The colour mixed with white, for areas behind dark text."""
    return tuple(1 - share * (1 - part) for part in mpl.colors.to_rgb(color))


def canvas(width=7.2, height=3.2, x=(0, 100), y=(0, 40)):
    """A figure without axes for boxes and arrows, in the coordinates given."""
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set(xlim=x, ylim=y)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, width, height, text="", color=C.blue, size=10, **options):
    """A labelled box with its lower left corner at x, y. Returns its center."""
    style = mpl.patches.FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle="round,pad=0,rounding_size=0.8",
        facecolor=options.pop("fill", tint(color)),
        edgecolor=color,
        linewidth=1.3,
        zorder=2,
    )
    ax.add_patch(style)
    center = (x + width / 2, y + height / 2)
    ax.text(*center, text, ha="center", va="center", fontsize=size, color=C.ink, zorder=3, **options)
    return center


def arrow(ax, start, end, text="", color=C.gray, offset=(0, 1.2), size=9, **options):
    """An arrow from start to end with a label at its middle, moved by the offset."""
    ax.annotate(
        "",
        end,
        start,
        zorder=4,
        arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.4, "shrinkA": 0, "shrinkB": 0, **options},
    )
    if text:
        middle = [(a + b) / 2 + shift for a, b, shift in zip(start, end, offset)]
        ax.text(*middle, text, ha="center", va="center", fontsize=size, color=C.ink, zorder=5)


def sessions(ax, lanes, last, notes=()):
    """Who does what when: one row per session, time runs to the right.

    lanes   {"Alice": [(start, end, text, kind), ...], ...}; kind is "work", "wait", "commit",
            "error" or "idle" (a transaction that is open and does nothing)
    last    the end of the time axis
    notes   [(time, text), ...] vertical marks with a label on top
    """
    colors = [C.blue, C.orange, C.aqua, C.violet]
    for row, (name, spans) in enumerate(lanes.items()):
        y, own = -row, colors[row]
        ax.text(-0.02 * last, y, name, ha="right", va="center", fontsize=11, weight="bold", color=C.ink)
        ax.plot([0, last], [y, y], color=C.light, lw=1, zorder=0)
        for start, end, text, kind in spans:
            color = {"wait": C.red, "commit": C.green, "error": C.red, "idle": own}.get(kind, own)
            filled = kind in ("commit", "error")
            ax.add_patch(
                mpl.patches.FancyBboxPatch(
                    (start, y - 0.27),
                    end - start,
                    0.54,
                    boxstyle=f"round,pad=0,rounding_size={0.008 * last}",
                    mutation_aspect=8 / last,
                    facecolor=color if filled else tint(color, 0.05 if kind == "idle" else 0.16),
                    edgecolor=color,
                    linewidth=1.2,
                    linestyle="--" if kind in ("wait", "idle") else "-",
                    zorder=2,
                )
            )
            ink = "white" if filled else C.ink
            ax.text((start + end) / 2, y, text, ha="center", va="center", fontsize=8.5, color=ink, zorder=3)
    for time, text in notes:
        ax.plot([time, time], [0.42, -len(lanes) + 0.58], color=C.gray, lw=1, ls=":", zorder=1)
        ax.text(time, 0.46, text, ha="center", va="bottom", fontsize=9, color=C.ink)
    ax.set(xlim=(0, last), ylim=(-len(lanes) + 0.45, 0.75))
    ax.annotate(
        "",
        (last, -len(lanes) + 0.55),
        (0, -len(lanes) + 0.55),
        arrowprops={"arrowstyle": "->", "color": C.gray},
    )
    ax.text(last, -len(lanes) + 0.5, "time", ha="right", va="top", fontsize=9, color=C.gray)
    ax.axis("off")
