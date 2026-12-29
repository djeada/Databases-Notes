"""Figures for the note on monitoring."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = (ROOT / "notes/11_security_best_practices/05_performance_monitoring_and_tuning.md").read_text()


def evening():
    lines = NOTE.partition("$ python -m rush_hour")[2].partition("```")[0].strip().splitlines()[1:]
    table = np.array([[float(re.sub("[,%]", "", v).replace("-", "nan")) for v in x.split()] for x in lines])
    second, commits, pages, ratio, working, waiting = table.T
    pages = np.where(np.isnan(ratio), np.nan, pages)
    fig, axes = plt.subplots(4, 1, figsize=(7.8, 6.6), sharex=True)
    axes[0].plot(second, commits, "o-", color=C.blue, ms=4)
    axes[0].set_yticks([0, 500], ["0", "500"])
    axes[0].set_title("Commits per second", fontsize=10.5)
    axes[1].plot(second, working, "o-", color=C.orange, ms=4)
    axes[1].plot(second, waiting, "o-", color=C.red, ms=4)
    axes[1].set_title("Sessions, of 8", fontsize=10.5)
    axes[1].text(12.5, 5.8, "working", color=C.orange, va="center")
    axes[1].text(20.5, 5.8, "waiting\nfor a lock", color=C.red, va="center")
    axes[2].plot(second, pages, "o-", color=C.violet, ms=4)
    axes[2].set(yscale="log", ylim=(3, 5000))
    axes[2].set_yticks([10, 100, 1000], ["10", "100", "1,000"])
    axes[2].set_title("Pages per commit", fontsize=10.5)
    axes[3].plot(second, ratio, "o-", color=C.green, ms=4)
    axes[3].set(ylim=(min(65, np.nanmin(ratio) - 2), 104), xlabel="second", xlim=(-0.5, 23.5))
    axes[3].set_yticks([70, 80, 90, 100], ["70%", "80%", "90%", "100%"])
    axes[3].set_title("Cache hit ratio", fontsize=10.5)
    for ax in axes:
        ax.axvspan(5.5, 11.5, color=C.orange, alpha=0.1, lw=0)
        ax.axvspan(15.5, 19.5, color=C.red, alpha=0.1, lw=0)
    top = max(commits)
    axes[0].set_ylim(0, top * 1.35)
    axes[0].text(8.5, top * 1.2, "the new version", ha="center", va="center", color=C.ink)
    axes[0].text(17.5, top * 1.2, "the coffee", ha="center", va="center", color=C.ink)
    fig.align_ylabels()
    fig.tight_layout(h_pad=0.8)
    save(fig, __file__, "evening")


def silence():
    minutes = np.linspace(0, 200, 400)
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    for rate, color, text, at in (
        (100, C.blue, "100 per hour", (13, 3e-8)),
        (20, C.violet, "20 per hour", (47, 1.2e-5)),
        (5, C.orange, "5 orders per hour", (112, 1.2e-3)),
    ):
        ax.plot(minutes, np.exp(-rate * minutes / 60), color=color)
        ax.text(*at, text, color=color, va="center")
    ax.axhline(np.exp(-14), color=C.red, ls="--", lw=1.4)
    ax.text(
        148, np.exp(-14) * 2, "alarm: 14 orders expected, none came", color=C.red, ha="right", va="bottom"
    )
    ax.set(yscale="log", ylim=(1e-8, 1.5), xlim=(0, 200), xlabel="minutes without an order")
    ax.set_yticks(
        [1, 1e-2, 1e-4, 1e-6, 1e-8], ["1", "1 in 100", "1 in 10,000", "1 in a million", "1 in 100 million"]
    )
    ax.set_title("How likely is such a silence by chance?")
    save(fig, __file__, "silence")


if __name__ == "__main__":
    use_style()
    evening()
    silence()
