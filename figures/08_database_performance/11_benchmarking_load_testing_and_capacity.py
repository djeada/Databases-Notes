"""Figures for the note on benchmarks."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = (ROOT / "notes/08_database_performance/11_benchmarking_load_testing_and_capacity.md").read_text()


def stall():
    """Who meets a standstill between second 2 and second 3? Calculated, the percentiles are measured."""
    marks = {
        name: re.search(rf"^{name} +[\d,]+ +[\d.]+ ms +([\d.]+) ms +([\d.]+) ms", NOTE, re.MULTILINE).groups()
        for name in ("wait for answers", "come when they do")
    }
    quick = np.concatenate([np.arange(0, 2, 0.02), np.arange(3, 5, 0.02)])
    arrivals = np.arange(0, 5, 0.02)
    waiting = np.where((arrivals >= 2) & (arrivals < 3), 1000 * (3 - arrivals), 0)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.5), sharey=True)
    axes[0].plot(quick, 0 * quick, "o", ms=3, color=C.blue)
    axes[0].plot([1.94, 1.98, 2.02, 2.06], [1000] * 4, "o", ms=5, color=C.red)
    axes[0].text(2.2, 960, "one request\nfor each client", va="top", color=C.ink, fontsize=10)
    axes[0].set_title("Clients wait for answers")
    slow = waiting > 0
    axes[1].plot(arrivals[~slow], waiting[~slow], "o", ms=3, color=C.blue)
    axes[1].plot(arrivals[slow], waiting[slow], "o", ms=3, color=C.red)
    axes[1].text(2.75, 800, "everybody who came\nin this second", va="top", color=C.ink, fontsize=10)
    axes[1].set_title("Requests come when they do")
    for ax, (p95, p99) in zip(axes, marks.values(), strict=True):
        ax.axvspan(2, 3, color=C.gray, alpha=0.12, lw=0)
        text = f"measured\np95 {float(p95):,.1f} ms\np99 {float(p99):,.1f} ms"
        ax.text(0.05, 960, text, va="top", color=C.gray, fontsize=10)
        ax.set(xlabel="arrival, seconds after the start", xlim=(-0.1, 5.1), ylim=(-40, 1100))
        ax.set_yticks([0, 250, 500, 750, 1000], ["0", "250", "500", "750", "1,000"])
    axes[0].set_ylabel("time until the answer, ms")
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "stall")


def curve():
    rows = re.findall(r"^ +(\d+)% +[\d,]+ +([\d.]+) ms +([\d.]+) ms$", NOTE, re.MULTILINE)
    share, median, p99 = np.array(rows, dtype=float).T
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ax.axvspan(100, 115, color=C.red, alpha=0.08, lw=0)
    ax.plot(share, p99, "o-", color=C.orange)
    ax.plot(share, median, "o-", color=C.blue)
    ax.text(share[-3] - 2, p99[-3] + 14, "99th percentile", ha="right", color=C.ink)
    ax.text(114.5, median[-1] * 0.42, "median", ha="right", color=C.ink)
    ax.set(
        xlim=(5, 115), ylim=(0, max(p99) * 1.1), xlabel="requests, as a share of the most that is possible"
    )
    ax.set_ylabel("time until the answer, ms")
    ax.set_xticks([10, 30, 50, 70, 90, 100, 110], ["10%", "30%", "50%", "70%", "90%", "100%", "110%"])
    ax.set_title("Quiet for a long time, then steep")
    save(fig, __file__, "curve")


if __name__ == "__main__":
    use_style()
    stall()
    curve()
