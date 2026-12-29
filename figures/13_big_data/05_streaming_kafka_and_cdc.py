"""Figures for the note on streams of events."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/13_big_data")]
from dbviz import C, plt, save, use_style
from late_orders import BROKEN, REPAIRED, clock, orders

NOTE = (ROOT / "notes/13_big_data/05_streaming_kafka_and_cdc.md").read_text()
SIZE = 300


def clocks():
    rows = re.findall(r"^(12:\d\d) +(\d+) +(\d+)$", NOTE, re.MULTILINE)
    x = np.arange(len(rows))
    fig, ax = plt.subplots(figsize=(7.6, 3.3))
    for shift, column, color, label in (
        (-0.2, 1, C.blue, "bought in this window (event time)"),
        (0.2, 2, C.orange, "arrived in this window (processing time)"),
    ):
        values = [int(row[column]) for row in rows]
        ax.bar(x + shift, values, 0.37, color=color, label=label)
        for place, value in zip(x + shift, values):
            ax.text(place, value + 7, value, ha="center", fontsize=9.5)
    ax.set_xticks(x, [f"{row[0]}\nto {clock((int(row[0][3:]) + 5) * 60)}" for row in rows])
    ax.grid(axis="x", visible=False)
    ax.set(ylim=(0, 520), ylabel="orders")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncols=2, columnspacing=1.5)
    save(fig, __file__, "clocks")


def watermark(patience=60):
    latest, edge = 0, []
    good, late = [], []
    for event, arrival in orders():
        latest = max(latest, event)
        closed = (latest - patience) // SIZE * SIZE
        edge.append((closed, arrival))
        (late if (event // SIZE + 1) * SIZE <= closed else good).append((event, arrival))
    fig, ax = plt.subplots(figsize=(7.4, 5.4))
    for points, color, size, label in (
        (good, C.blue, 2.5, "counted in its window"),
        (late, C.red, 3.5, "too late, the window was closed"),
    ):
        ax.plot(*np.array(points).T / 60, ".", color=color, ms=size, label=label, zorder=3)
    ax.plot(*np.array(edge).T / 60, color=C.ink, lw=1.3, drawstyle="steps-post", zorder=2)
    ax.axhspan(BROKEN / 60, REPAIRED / 60, color=C.light, alpha=0.5, lw=0, zorder=0)
    ax.text(
        36.6,
        (BROKEN + REPAIRED) / 120,
        "the line is broken,\nnothing arrives",
        ha="right",
        va="center",
        fontsize=9.5,
    )
    ax.annotate("windows to the left of this\nline are closed", (15, 19), (10.4, 24.2), fontsize=9.5, va="center",
                arrowprops={"arrowstyle": "-", "color": C.gray, "lw": 1})  # fmt: skip
    ticks = range(10, 41, 5)
    ax.set_xticks(ticks, [clock(60 * t) for t in ticks])
    ax.set_yticks(ticks, [clock(60 * t) for t in ticks])
    ax.set(xlim=(10, 37), ylim=(10, 37), xlabel="bought (event time)", ylabel="arrived (processing time)")
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.0), ncols=2, markerscale=3, handletextpad=0.1)
    save(fig, __file__, "watermark")


if __name__ == "__main__":
    use_style()
    clocks()
    watermark()
