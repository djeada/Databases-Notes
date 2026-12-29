"""Figures for the note on Hadoop and HDFS."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/13_big_data/02_hadoop_and_hdfs.md").read_text()
COLORS = (C.blue, C.orange, C.aqua, C.violet, C.yellow)


def blocks():
    before, after = (
        [
            set(places.split())
            for places in re.findall(r"^ +\d  \d,\d{3},\d{3}   ([\d ]+)$", report, re.MULTILINE)
        ]
        for report in NOTE.split("on the DataNodes\n")[1:3]
    )
    assert len(before) == len(after) == 5
    fig, ax = canvas(7.6, 3.5, x=(0, 101), y=(0, 46))
    for left, places, title in ((8, before, "before"), (58, after, "after DataNode 2 has died")):
        ax.text(left, 43, title, fontsize=11.5, weight="bold", color=C.ink)
        for node in range(4):
            x, dead = left + node * 11, title != "before" and node == 1
            ax.add_patch(
                plt.Rectangle(
                    (x, 7), 9, 33, fc="white", ec=C.red if dead else C.gray, lw=1.3, ls="--" if dead else "-"
                )
            )
            ax.text(
                x + 4.5,
                3.5,
                f"{node + 1}",
                ha="center",
                va="center",
                fontsize=11,
                color=C.red if dead else C.ink,
            )
            for number, nodes in enumerate(places):
                if str(node + 1) not in nodes:
                    continue
                new = str(node + 1) not in before[number]
                y = 34 - number * 6.4
                color = COLORS[number]
                ax.add_patch(
                    plt.Rectangle((x + 1, y), 7, 5, fc=color if new else tint(color, 0.3), ec=color, lw=1.2)
                )
                ax.text(x + 4.5, y + 2.4, number, ha="center", va="center", fontsize=10,
                        color="white" if new else C.ink, weight="bold" if new else "normal")  # fmt: skip
    ax.text(0, 3.5, "Node", fontsize=11, va="center", color=C.ink)
    ax.text(
        80,
        -1.5,
        "full color: a copy made after the accident",
        ha="center",
        va="center",
        fontsize=9.5,
        color=C.gray,
    )
    save(fig, __file__, "blocks")


def speedup():
    share = float(re.search(r"^([\d.]+)% of the", NOTE, re.MULTILINE)[1]) / 100
    rows = re.findall(r"^ +(\d+) +[\d.]+ +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+)$", NOTE, re.MULTILINE)
    assert len(rows) == 5
    n, _, measured, _, divided = np.array(rows, float).T
    x = np.linspace(1, 70, 400)
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    ax.plot(x, x, color=C.light, lw=1.6)
    ax.text(27.5, 32.5, "twice the reducers,\ntwice the speed", ha="right", fontsize=9.5, color=C.gray)
    ax.axhline(1 / share, color=C.gray, lw=1, ls=":")
    ax.text(70, 1 / share + 0.7, f"limit 1/s = {1 / share:.0f}", ha="right", fontsize=9.5, color=C.gray)
    ax.plot(x, 1 / (share + (1 - share) / x), color=C.blue, lw=1.8, label="Amdahl's law, s = 0.061", zorder=2)
    ax.plot(n, measured, "o", color=C.blue, label="measured", zorder=3)
    ax.plot(n, divided, "o--", color=C.orange, lw=1.2, label="the ten most popular books divided", zorder=3)
    ax.set(xlim=(0, 70), ylim=(0, 36), xlabel="reducers", ylabel="speed-up of the reduce step")
    ax.set_xticks([4, 8, 16, 32, 64])
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncols=3, columnspacing=1.5, handletextpad=0.5)
    save(fig, __file__, "speedup")


if __name__ == "__main__":
    use_style()
    blocks()
    speedup()
