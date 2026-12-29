"""Figures for the note on Redis."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, mpl, plt, save, tint, use_style

NOTE = (ROOT / "notes/12_database_engines/10_redis.md").read_text()


def blocked():
    rows = re.findall(
        r"^(KEYS|SCAN) +took +(\d+) ms, the slowest PING meanwhile +([\d.]+) ms$", NOTE, re.MULTILINE
    )
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 4.1), sharex=True)
    longest = max(int(row[1]) for row in rows)
    for ax, (name, took, slowest) in zip(axes, rows):
        took, slowest = int(took), float(slowest)
        if name == "KEYS":
            ax.broken_barh([(0, took)], (0.62, 0.3), facecolor=tint(C.blue, 0.3), edgecolor=C.blue)
            ax.text(took / 2, 0.77, "KEYS, one command", ha="center", va="center", fontsize=9.5, color=C.ink)
            ax.broken_barh([(took - slowest, slowest)], (0.12, 0.3), facecolor=tint(C.red), edgecolor=C.red)
            text = f"PING waits {slowest:.0f} ms"
            ax.text(took - slowest / 2, 0.27, text, ha="center", va="center", fontsize=9.5, color=C.ink)
            free = np.arange(took + 8, longest * 1.03, 8)
        else:
            step = took / 60
            pieces = [(n * step, step * 0.72) for n in range(60)]
            ax.broken_barh(pieces, (0.62, 0.3), facecolor=tint(C.blue, 0.3), edgecolor=C.blue, linewidth=0.8)
            free = np.arange(0, 60) * step + 0.86 * step
            label = f"every PING is answered within {slowest:.1f} ms"
            ax.text(took / 2, 0.0, label, ha="center", va="center", fontsize=9.5, color=C.ink)
        ax.plot(free, np.full(len(free), 0.27), "|", color=C.green, ms=11, mew=1.6)
        ax.set_yticks([0.77, 0.27], [name, "PING"])
        ax.set(ylim=(-0.12, 1), xlim=(-4, longest * 1.03))
        ax.tick_params(axis="y", length=0, labelsize=11, labelcolor=C.ink)
        ax.grid(axis="y", visible=False)
        ax.spines["left"].set_visible(False)
    axes[1].set_xlabel(
        "milliseconds (the pieces of SCAN are drawn larger than they are: there are a thousand)"
    )
    axes[0].set_title("One client searches a million keys, another sends PING")
    fig.tight_layout()
    save(fig, __file__, "blocked")


def policies():
    rows = re.findall(r"^allkeys-(\w+) +(\d+)% +(\d+)%$", NOTE, re.MULTILINE)
    best = int(re.search(r"send (\d+)% of the requests", NOTE)[1])
    fig, ax = plt.subplots(figsize=(7.4, 3.5))
    x = np.array([0, 1.25])
    names = {"random": "random", "lru": "LRU: longest unused", "lfu": "LFU: least often used"}
    for number, (name, *shares) in enumerate(rows):
        place = x + (number - 1) * 0.31
        shares = [int(share) for share in shares]
        ax.bar(place, shares, 0.29, color=(C.gray, C.blue, C.orange)[number], label=names[name])
        for a, share in zip(place, shares):
            ax.text(a, share + 1.5, f"{share}%", ha="center", fontsize=9.5, color=C.ink)
    ax.plot([-0.5, 0.5], [best, best], ls="--", color=C.ink, lw=1.2)
    ax.text(0, best + 1.8, f"the most active customers: {best}%", ha="center", fontsize=9.5, color=C.ink)
    ax.set_xticks(x, ["1 request per visit", "5 requests per visit"], fontsize=11, color=C.ink)
    ax.tick_params(axis="x", length=0)
    ax.yaxis.set_major_formatter(mpl.ticker.PercentFormatter(decimals=0))
    ax.set(ylim=(0, 100), xlim=(-0.6, 1.85))
    ax.grid(axis="x", visible=False)
    ax.set_title("Requests answered from the cache")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncols=3, fontsize=9.5)
    save(fig, __file__, "policies")


if __name__ == "__main__":
    use_style()
    blocked()
    policies()
