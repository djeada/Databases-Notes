"""Figures for the overview of distributed databases."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style


def lane(ax, y, name, start=0, end=10, color=C.gray):
    ax.plot([start, end], [y, y], color=tint(color, 0.6), lw=1.3, zorder=1)
    ax.text(-0.15, y, name, ha="right", va="center", fontsize=10.5)


def message(ax, x0, y0, x1, y1, color, lost=False):
    """An arrow from (x0, y0) to (x1, y1). A lost one ends halfway with a cross."""
    if lost:
        x1, y1 = (x0 + x1) / 2, (y0 + y1) / 2
        ax.plot(x1, y1, marker="X", ms=11, color=C.red, mec="white", zorder=5)
    style = {"arrowstyle": "-" if lost else "-|>", "color": color, "lw": 1.7, "shrinkA": 0, "shrinkB": 0}
    ax.annotate("", (x1, y1), (x0, y0), arrowprops=style, zorder=3)


def blank(ax):
    ax.grid(visible=False)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines[:].set_visible(False)


def silence():
    fig, axes = plt.subplots(1, 3, figsize=(10, 2.9), sharey=True)
    titles = ("The request is lost", "The answer is lost", "The server is slow")
    for ax, title in zip(axes, titles):
        blank(ax)
        ax.set_title(title, fontsize=11.5, pad=12)
        ax.set(xlim=(0, 10), ylim=(-0.75, 1.55))
        for y in (0, 1):
            ax.plot([0, 10], [y, y], color=C.gray, lw=1.2, alpha=0.6)
        ax.plot([7, 7], [0.93, 1.07], color=C.ink, lw=2)
        ax.text(7, 1.16, "gives up", ha="center", fontsize=9.5)
        ax.plot([1, 7], [1, 1], color=C.orange, lw=5, solid_capstyle="butt", zorder=2)
        ax.text(1, 1.16, "COMMIT", ha="center", fontsize=9.5)
    message(axes[0], 1, 1, 2.6, 0, C.blue, lost=True)
    axes[0].text(5, -0.3, "nothing written", ha="center", color=C.gray, fontsize=10)
    message(axes[1], 1, 1, 2.6, 0, C.blue)
    message(axes[1], 3.4, 0, 5, 1, C.blue, lost=True)
    message(axes[2], 1, 1, 2.6, 0, C.blue)
    axes[2].plot([2.6, 7.7], [0, 0], color=C.blue, lw=5, alpha=0.35, solid_capstyle="butt", zorder=2)
    message(axes[2], 7.7, 0, 9.3, 1, C.blue)
    for ax, x in ((axes[1], 3.0), (axes[2], 7.7)):
        ax.plot(x, 0, "o", ms=9, color=C.aqua, zorder=5)
        ax.text(x, -0.3, "order written", ha="center", color=C.aqua, fontsize=10, weight="bold")
    for y, name in ((1, "program"), (0, "server")):
        axes[0].text(-0.3, y, name, ha="right", va="center", fontsize=10.5)
    fig.tight_layout(w_pad=1.5)
    save(fig, __file__, "silence")


def doubt():
    fig, axes = plt.subplots(2, 1, figsize=(9.4, 5.6))
    for ax, title in zip(axes, ("Everything works", "The coordinator dies before it has decided")):
        blank(ax)
        ax.set(xlim=(0, 10), ylim=(-0.45, 2.6))
        ax.set_title(title, loc="left", fontsize=12)
        dies = ax is axes[1]
        for y, name in ((2, "coordinator"), (1, "orders"), (0, "stock")):
            if not (dies and y == 2):
                lane(ax, y, name)
        for y in (0, 1):
            message(ax, 0.9, 2, 1.3 + 0.15 * (1 - y), y, C.blue)
            message(ax, 1.75 + 0.15 * (1 - y), y, 2.3, 2, C.blue)
            ax.plot(1.65 + 0.15 * (1 - y), y, "o", ms=8, color=C.violet, zorder=6)
        ax.text(0.85, 2.17, "prepare!", ha="center", fontsize=9.5, color=C.blue)
        ax.text(2.27, 1.17, "promised", ha="left", fontsize=9.5, color=C.violet)
    ax = axes[0]
    ax.plot(2.75, 2, "o", ms=10, color=C.aqua, zorder=6)
    ax.text(2.75, 2.2, "“commit” is on the disk", ha="left", fontsize=9.5, color=C.aqua, weight="bold")
    for y in (0, 1):
        message(ax, 2.95, 2, 3.35 + 0.15 * (1 - y), y, C.aqua)
        ax.plot(3.5 + 0.1 * (1 - y), y, "o", ms=8, color=C.aqua, zorder=6)
    ax.plot([0.6, 3.6], [0, 0], color=C.orange, lw=9, alpha=0.45, solid_capstyle="butt", zorder=2)
    ax.text(3.95, 0, "the row is locked only here", va="center", fontsize=10, color=C.orange,
            bbox={"fc": "white", "ec": "none", "pad": 2})  # fmt: skip
    ax = axes[1]
    ax.plot([0, 2.6], [2, 2], color=C.gray, lw=1.2, alpha=0.6)
    ax.plot([7.6, 10], [2, 2], color=C.gray, lw=1.2, alpha=0.6)
    ax.text(-0.15, 2, "coordinator", ha="right", va="center", fontsize=10.5)
    ax.plot(2.6, 2, marker="X", ms=14, color=C.red, mec="white", zorder=6)
    ax.text(2.85, 2, "dead", va="center", color=C.red, weight="bold", fontsize=10.5)
    ax.plot(7.6, 2, "o", ms=10, color=C.blue, zorder=6)
    ax.text(7.6, 2.2, "a new one reads the log: roll back", ha="center", fontsize=9.5, color=C.blue)
    for y in (0, 1):
        message(ax, 7.75, 2, 8.2 + 0.15 * (1 - y), y, C.blue)
    ax.plot([0.6, 8.35], [0, 0], color=C.orange, lw=9, alpha=0.45, solid_capstyle="butt", zorder=2)
    ax.text(5, 0.22, "in doubt: Bob waits, a restart does not help", ha="center", fontsize=10, color=C.orange)
    fig.tight_layout(h_pad=1.5)
    save(fig, __file__, "doubt")


if __name__ == "__main__":
    use_style()
    silence()
    doubt()
