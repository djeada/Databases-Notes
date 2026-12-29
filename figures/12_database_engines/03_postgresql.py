"""Figures for the note on PostgreSQL."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/03_postgresql.md"


def snapshot():
    """Both snapshots and all versions of the page are read from the note."""
    text = NOTE.read_text()
    snapshots = re.findall(r"^ (\d+):(\d+):(\d*)$", text, re.MULTILINE)
    versions = [
        tuple(map(int, row)) for row in re.findall(r"^ +([1-4]) \| +(\d+) \| +(\d+)$", text, re.MULTILINE)
    ]
    book = [row for row in versions if row[0] in (2, 4)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2), sharey=True)
    first, last = 758, 765
    for ax, (_, end, running), title in zip(
        axes, snapshots, ("Before Bob's COMMIT", "After it"), strict=True
    ):
        end, running = int(end), {int(running)} if running else set()
        for number in range(first, last + 1):
            color, word = C.green, "past"
            if number in running:
                color, word = C.orange, "running"
            elif number >= end:
                color, word = C.gray, "future"
            ax.add_patch(plt.Rectangle((number - 0.46, 2.3), 0.92, 0.75, facecolor=tint(color, 0.3)))
            ax.text(number, 2.79, number, ha="center", va="center", fontsize=9)
            ax.text(number, 2.48, word, ha="center", va="center", fontsize=7.5)
        for y, (place, xmin, xmax), price in zip((1.3, 0.3), book, ("2,500", "2,700"), strict=True):
            past = [n and n < end and n not in running for n in (xmin, xmax)]
            visible = past[0] and not past[1]
            right = xmax or last + 0.5
            ax.add_patch(
                plt.Rectangle(
                    (xmin, y),
                    right - xmin,
                    0.6,
                    facecolor=tint(C.blue, 0.45) if visible else "white",
                    edgecolor=C.blue if visible else C.gray,
                    ls="-" if visible else "--",
                    lw=1.4,
                )
            )
            words = f"{price}: " + ("visible" if visible else "hidden")
            ax.text((xmin + right) / 2, y + 0.3, words, ha="center", va="center", fontsize=10)
            ax.text(first - 0.6, y + 0.3, f"place {place}", ha="right", va="center", fontsize=9, color=C.gray)
        listed = ",".join(map(str, sorted(running)))
        ax.set_title(f"{title}: snapshot {min(running or {end})}:{end}:{listed}", fontsize=11)
        ax.set(xlim=(first - 0.55, last + 0.6), ylim=(0, 3.1))
        ax.axis("off")
    fig.tight_layout(w_pad=2.5)
    save(fig, __file__, "snapshot")


def numbers():
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4), width_ratios=(1, 1.45))
    now = 90
    left.add_patch(
        plt.matplotlib.patches.Wedge((0, 0), 1, now, now + 180, width=0.24, facecolor=tint(C.green, 0.4))
    )
    left.add_patch(
        plt.matplotlib.patches.Wedge((0, 0), 1, now + 180, now, width=0.24, facecolor=tint(C.gray, 0.3))
    )
    left.annotate("", (0, 1.03), (0, 1.32), arrowprops={"arrowstyle": "-|>", "color": C.ink, "lw": 1.5})
    left.text(0, 1.36, "now", ha="center", fontsize=10.5, weight="bold")
    left.text(-0.38, 0, "past", ha="center", va="center", fontsize=11)
    left.text(0.38, 0, "future", ha="center", va="center", fontsize=11)
    left.annotate("", (0, -1.03), (0, -1.32), arrowprops={"arrowstyle": "-|>", "color": C.red, "lw": 1.5})
    left.text(0, -1.5, "older rows would\nvanish here", ha="center", va="center", fontsize=10, color=C.red)
    turn = np.radians(np.linspace(62, 28, 40))
    left.plot(1.12 * np.cos(turn), 1.12 * np.sin(turn), color=C.ink, lw=1.2)
    left.annotate(
        "",
        (1.12 * np.cos(turn[-1]) + 0.03, 1.12 * np.sin(turn[-1]) - 0.06),
        (1.12 * np.cos(turn[-1]), 1.12 * np.sin(turn[-1])),
        arrowprops={"arrowstyle": "-|>", "color": C.ink, "lw": 1.2},
    )
    left.set(xlim=(-1.4, 1.4), ylim=(-1.75, 1.6), aspect="equal")
    left.axis("off")

    days = np.array([0, 300])
    for rate, color in ((100, C.blue), (300, C.violet), (1000, C.orange)):
        end = 2**31 / rate / 86400
        line = np.array([0, min(end, days[1])])
        right.plot(line, line * rate * 86400 / 1e9, color=color)
        right.plot(end, 2**31 / 1e9, "o", color=C.red, zorder=4)
        right.text(end, 2.23, f"{end:.0f} days", ha="center", fontsize=9.5, color=C.red)
    right.text(150, 1.12, "100 per second", fontsize=9.5)
    right.text(54, 1.12, "300", fontsize=9.5)
    right.text(17, 1.12, "1,000", fontsize=9.5)
    for level, name in ((0.2, "cleaning is forced"), (1.6, "cleaning in a hurry"), (2**31 / 1e9, "")):
        right.axhline(level, color=C.gray, lw=1, ls="--", zorder=0)
        right.text(299, level + 0.03, name, ha="right", fontsize=9, color=C.gray)
    right.set(xlabel="days without a successful vacuum", xlim=(0, 300), ylim=(0, 2.4))
    right.set_yticks([0, 0.2, 1.6, 2**31 / 1e9], ["0", "0.2", "1.6", "2.1"])
    right.set_title("Age of the oldest row (billion transactions)")
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "numbers")


if __name__ == "__main__":
    use_style()
    snapshot()
    numbers()
