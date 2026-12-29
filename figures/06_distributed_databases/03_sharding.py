"""Figures for the note on sharding."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/06_distributed_databases/03_sharding.md").read_text()
COLORS = [C.blue, C.orange, C.aqua, C.violet, C.red]


def rules():
    rows = re.findall(r"^([a-z ]+?)((?: +\d+\.\d){8})$", NOTE, re.MULTILINE)
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.5), sharey=True)
    for ax, first, title in zip(axes, (0, 4), ("All orders", "New orders (December 2025)")):
        for row, (_, numbers) in enumerate(rows):
            start = 0
            for shard, share in enumerate(map(float, numbers.split()[first : first + 4])):
                ax.barh(
                    -row, share, 0.6, start, color=tint(COLORS[shard], 0.8), edgecolor="white", linewidth=1.5
                )
                if share:
                    text = f"{share:.0f}%" if share < 100 else "100% on shard 4"
                    ax.text(
                        start + share / 2, -row, text, ha="center", va="center", fontsize=9, color="white"
                    )
                start += share
        ax.set_title(title, pad=24)
        ax.set_xticks([])
        ax.grid(visible=False)
        ax.spines[["bottom", "left"]].set_visible(False)
        ax.tick_params(length=0)
        for shard in range(4):
            ax.text(12.5 + 25 * shard, 0.52, f"shard {shard + 1}", ha="center", fontsize=9, color=C.gray)
    axes[0].set_yticks([-n for n in range(len(rows))], [name for name, _ in rows], color=C.ink)
    fig.tight_layout()
    save(fig, __file__, "rules")


def move():
    rows = dict(re.findall(r"^(before|cleaned) +((?:[\d,]+ *){5})$", NOTE, re.MULTILINE))
    before, after = (
        [int(n.replace(",", "")) / 1000 for n in rows[name].split()] for name in ("before", "cleaned")
    )
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = np.arange(5)
    ax.bar(x, after, 0.62, color=[C.blue] * 4 + [C.orange])
    gone = np.array(before[:4]) - after[:4]
    ax.bar(x[:4], gone, 0.62, after[:4], color=tint(C.orange, 0.25), edgecolor=C.orange, ls="--")
    for n in range(5):
        ax.text(n, after[n] / 2, f"{after[n]:.0f}", ha="center", va="center", color="white", weight="bold")
        if n < 4:
            ax.text(n, after[n] + gone[n] / 2, f"{gone[n]:.0f}", ha="center", va="center", fontsize=9.5)
    ax.set_xticks(x, [f"shard {n + 1}" for n in x])
    ax.grid(axis="x", visible=False)
    ax.set(ylabel="thousand orders", ylim=(0, 275))
    ax.set_title("A fifth server takes a fifth from each of the others")
    save(fig, __file__, "move")


if __name__ == "__main__":
    use_style()
    rules()
    move()
