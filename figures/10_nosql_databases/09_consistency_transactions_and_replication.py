"""Figures for the note on consistency settings and replica sets."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/10_nosql_databases/09_consistency_transactions_and_replication.md"


def outage():
    text = NOTE.read_text()
    runs = [
        [int(n) for n in line.split()]
        for line in re.findall(r"^orders per second +(.+)$", text, re.MULTILINE)
    ]
    missing = re.findall(r"^of these missing +([\d,]+)$", text, re.MULTILINE)
    fig, axes = plt.subplots(2, 1, figsize=(8, 4.4), sharex=True, sharey=True)
    for ax, counts, lost, concern in zip(axes, runs, missing, ("w: 1", 'w: "majority"')):
        counts = counts[:-1]  # the last second is not complete
        ax.bar([second + 0.5 for second in range(len(counts))], counts, 0.86, color=C.blue)
        ax.axvline(3, color=C.red, lw=1.4)
        ax.set_title(f"{concern}   (confirmed orders missing: {lost})", fontsize=11.5)
        ax.grid(axis="x", visible=False)
        ax.yaxis.set_major_formatter(lambda value, _: f"{value:,.0f}")
    top = max(max(counts) for counts in runs) * 1.12
    axes[0].set(ylim=(0, top), xticks=range(0, len(runs[0]), 2))
    axes[0].text(3.2, top * 0.86, "the primary is killed", color=C.ink, fontsize=9.5)
    axes[0].text(8.5, top * 0.32, "no primary", color=C.gray, fontsize=10, ha="center")
    axes[1].set_xlabel("seconds")
    fig.supylabel("orders confirmed per second", fontsize=10.5, color=C.gray)
    fig.tight_layout()
    save(fig, __file__, "outage")


def rollback():
    fig, ax = plt.subplots(figsize=(9, 3.7))
    # time axis: 0 to 100; servers from top to bottom
    up = {1: [(0, 50), (74, 100)], 2: [(0, 14), (54, 100)], 3: [(0, 14), (54, 100)]}
    primary = {1: (0, 50), 2: (60, 100)}
    orders = {
        1: [(5, "104", 1), (22, "105", 0), (31, "106", 0), (86, "107", 1)],
        2: [(6.5, "104", 1), (65, "107", 1)],
        3: [(6.5, "104", 1), (66.5, "107", 1)],
    }
    for server, spans in up.items():
        y = -server
        ax.text(-1.5, y, f"server {server}", ha="right", va="center", weight="bold")
        for start, end in spans:
            ax.barh(y, end - start, 0.52, start, color=tint(C.gray, 0.13), zorder=1)
        if server in primary:
            start, end = primary[server]
            ax.barh(y, end - start, 0.52, start, color=tint(C.blue, 0.22), zorder=2)
        for x, name, lasting in orders[server]:
            color = C.green if lasting else C.red
            ax.text(
                x + 1.5,
                y,
                name,
                ha="center",
                va="center",
                fontsize=9,
                color="white",
                zorder=4,
                bbox={"boxstyle": "round,pad=0.3", "fc": color, "ec": color},
            )
    ax.text(38, -1, "primary", va="center", ha="left", fontsize=9.5, color=C.ink, zorder=3)
    ax.text(86, -2, "primary", va="center", ha="left", fontsize=9.5, color=C.ink, zorder=3)
    for start, end, y in ((14, 54, -2), (14, 54, -3), (50, 74, -1)):
        ax.text((start + end) / 2, y, "no power", ha="center", va="center", fontsize=9.5, color=C.gray)
    ax.annotate(
        "105 and 106 are\nrolled back",
        (76, -0.72),
        (76, -0.28),
        ha="center",
        va="center",
        fontsize=9.5,
        color=C.ink,
        arrowprops={"arrowstyle": "-|>", "color": C.red, "lw": 1.4},
    )
    ax.annotate(
        "server 2 is elected",
        (60, -1.7),
        (60, -1.44),
        ha="center",
        va="center",
        fontsize=9.5,
        color=C.ink,
        arrowprops={"arrowstyle": "-", "color": C.blue, "lw": 1.2},
    )
    ax.annotate("", (100, -3.55), (0, -3.55), arrowprops={"arrowstyle": "->", "color": C.gray})
    ax.text(100, -3.62, "time", ha="right", va="top", fontsize=9, color=C.gray)
    ax.set(xlim=(-10, 101), ylim=(-3.85, -0.05))
    ax.axis("off")
    save(fig, __file__, "rollback")


if __name__ == "__main__":
    use_style()
    outage()
    rollback()
