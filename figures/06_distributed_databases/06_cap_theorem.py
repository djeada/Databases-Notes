"""Figures for the note on the CAP theorem."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/06_distributed_databases/06_cap_theorem.md").read_text()


def cut():
    fig, ax = plt.subplots(figsize=(9.6, 3.7))
    ax.axvspan(0, 20, ymin=0.06, ymax=0.93, color=tint(C.red, 0.09), lw=0)
    ax.text(10, 1.93, "the cable is broken", ha="center", color=C.red, fontsize=10.5)

    def bar(y, x0, x1, text, primary, at=None):
        color = C.blue if primary else tint(C.gray, 0.45)
        ax.barh(y, x1 - x0, 0.34, x0, color=color, edgecolor="white", lw=1.5, zorder=2)
        ax.text(
            at or (x0 + x1) / 2,
            y,
            text,
            ha="center",
            va="center",
            color="white" if primary else C.ink,
            fontsize=9.5,
        )

    bar(1.15, -5, 10, "primary", True, at=6.5)
    bar(1.15, 10, 24, "accepts no writes", False, at=14.5)
    bar(1.15, 24, 30, "primary", True)
    bar(0, -5, 11, "accept no writes", False)
    bar(0, 11, 24, "Lisbon is the primary", True, at=19)
    bar(0, 24, 30, "", False)

    def event(x, y, text, color, dy=0.3, marker="o"):
        ax.plot(x, y, marker, ms=11, color=color, mec="white", mew=1.5, zorder=5)
        ax.text(x, y + dy, text, ha="center", va="center", fontsize=9.5, color=color, weight="bold")

    event(2, 1.15, "sold to Alice", C.orange)
    event(14, 0, "sold to Bob", C.aqua, dy=-0.31)
    event(21.5, 1.15, "Alice’s purchase is undone", C.red, marker="X")
    ax.annotate(
        "", (21.5, 1.0), (21.5, 0.2), arrowprops={"arrowstyle": "-|>", "color": C.aqua, "lw": 2}, zorder=4
    )
    ax.text(21.9, 0.58, "sold to Bob", color=C.aqua, fontsize=9.5, va="center")
    ax.set_yticks([1.15, 0], ["Berlin", "Lisbon, Oslo"], color=C.ink)
    ax.set_xticks([0, 10, 20], ["0", "10 seconds", "repaired"])
    ax.set(xlim=(-5, 30), ylim=(-0.62, 2.12))
    ax.grid(visible=False)
    ax.spines[["left"]].set_visible(False)
    ax.tick_params(length=0)
    save(fig, __file__, "cut")


def quorum():
    rows = re.findall(r"^W=(\d)((?: +\d\.\d\d){5})$", NOTE, re.MULTILINE)
    n = len(rows)
    fig, ax = plt.subplots(figsize=(6.6, 5))
    for w, numbers in rows:
        w = int(w)
        for r, chance in enumerate(map(float, numbers.split()), 1):
            sure = r + w > n
            color = tint(C.blue, 0.75) if sure else tint(C.orange, 0.15 + 0.85 * chance)
            ax.add_patch(plt.Rectangle((r - 0.48, w - 0.48), 0.96, 0.96, fc=color, ec="none"))
            text = "never" if sure else f"{chance:.0%}"
            ax.text(r, w, text, ha="center", va="center", color="white" if sure or chance > 0.5 else C.ink)
    ax.add_patch(plt.Rectangle((2.52, 2.52), 0.96, 0.96, fill=False, ec=C.ink, lw=2.2))
    ax.set_xticks(
        range(1, n + 1),
        [f"{r}\n({n - r} may be missing)" if r == 1 else f"{r}\n({n - r})" for r in range(1, n + 1)],
    )
    ax.set_yticks(range(1, n + 1), [f"{w}  ({n - w})" for w in range(1, n + 1)])
    ax.set(
        xlim=(0.4, n + 0.6),
        ylim=(0.4, n + 0.6),
        xlabel="R, servers that a reader asks",
        ylabel="W, servers that confirm a write",
    )
    ax.set_title("How often is the answer old? Five servers")
    ax.grid(visible=False)
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    save(fig, __file__, "quorum")


if __name__ == "__main__":
    use_style()
    cut()
    quorum()
