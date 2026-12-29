"""Figures for the note on consistent hashing."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/06_distributed_databases")]
from dbviz import C, plt, save, tint, use_style
from ring import CIRCLE, SERVERS, arcs, place

NOTE = (ROOT / "notes/06_distributed_databases/05_consistent_hashing.md").read_text()
SEED = 2  # its rings have largest shares close to the averages of the simulation
COLORS = [C.blue, C.orange, C.aqua, C.violet, C.red]


def circle():
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.5))
    angle = {server: 360 * place(f"{server}/0") / CIRCLE for server in SERVERS}
    baskets = [360 * place(f"basket:{n}") / CIRCLE for n in range(1, 25)]
    for ax, servers in zip(axes, (SERVERS[:4], SERVERS)):
        ring = sorted((angle[server], SERVERS.index(server)) for server in servers)
        starts = [ring[-1][0] - 360] + [a for a, _ in ring]
        for start, (end, owner) in zip(starts, ring):
            t = np.radians(np.linspace(start, end, 200))
            ax.plot(np.sin(t), np.cos(t), color=COLORS[owner], lw=7, alpha=0.35, solid_capstyle="butt")
        for a, owner in ring:
            t = np.radians(a)
            ax.plot(
                np.sin(t),
                np.cos(t),
                "o",
                ms=18 if owner == 3 else 11,
                color=COLORS[owner],
                mec="white",
                zorder=4 - (owner == 3),
            )
            dx = 0.12 if owner == 2 else -0.08 if owner == 3 else 0
            ax.text(
                1.24 * np.sin(t + dx),
                1.17 * np.cos(t + dx),
                SERVERS[owner],
                ha="center",
                va="center",
                fontsize=10,
                color=C.ink,
            )
        for b in baskets:
            owner = next((o for a, o in ring if a >= b), ring[0][1])
            t = np.radians(b)
            new = owner == 4
            ax.plot(0.86 * np.sin(t), 0.86 * np.cos(t), "s", ms=6, color=COLORS[owner], zorder=3)
            if new:
                ax.plot(
                    0.86 * np.sin(t), 0.86 * np.cos(t), "s", ms=11, mfc="none", color=COLORS[owner], mew=1.2
                )
        t = np.radians(np.linspace(-28, 28, 50))
        ax.plot(0.5 * np.sin(t), 0.5 * np.cos(t), color=C.gray, lw=1.2)
        ax.annotate(
            "",
            (0.5 * np.sin(t[-1] + 0.05), 0.5 * np.cos(t[-1] + 0.05)),
            (0.5 * np.sin(t[-2]), 0.5 * np.cos(t[-2])),
            arrowprops={"arrowstyle": "-|>", "color": C.gray},
        )
        ax.text(0, 0.36, "clockwise", ha="center", fontsize=9, color=C.gray)
        moved = "a fifth joins" if len(servers) == 5 else "four servers"
        ax.text(0, -0.05, moved, ha="center", fontsize=12, weight="bold", color=C.ink)
        ax.set(xlim=(-1.5, 1.5), ylim=(-1.3, 1.3), aspect="equal")
        ax.axis("off")
    fig.tight_layout()
    save(fig, __file__, "circle")


def points():
    rows = re.findall(r"^ +([\d,]+) +([\d.]+)% +([\d.]+)% +([\d.]+)% ", NOTE, re.MULTILINE)
    v = np.array([int(row[0].replace(",", "")) for row in rows])
    found = np.array([float(row[2]) for row in rows])
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.4, 3.8), width_ratios=[1.15, 1])
    line = np.geomspace(1, 1000, 100)
    left.plot(line, 100 * np.sqrt(3 / (4 * line + 1)), color=C.blue, label="formula")
    left.plot(v, found, "o", color=C.orange, zorder=4, label="2,000 random rings")
    left.set(xscale="log", yscale="log", ylim=(2, 110), xlabel="points per server")
    left.set_xticks([1, 10, 100, 1000], ["1", "10", "100", "1,000"])
    left.set_yticks([3, 10, 30, 100], ["3%", "10%", "30%", "100%"])
    left.minorticks_off()
    left.legend(loc="lower left")
    left.set_title("Spread of the shares")
    rng = np.random.default_rng(SEED)
    for row, n in enumerate((1, 10, 100, 1000)):
        position, owner = rng.random(4 * n), np.arange(4 * n) // n
        start = 0
        for server, share in enumerate(100 * arcs(position, owner, 4)):
            right.barh(
                -row, share, 0.62, start, color=tint(COLORS[server], 0.75), edgecolor="white", linewidth=1.5
            )
            if share > 6:
                right.text(
                    start + share / 2,
                    -row,
                    f"{share:.0f}%",
                    ha="center",
                    va="center",
                    fontsize=9,
                    color="white",
                )
            start += share
    right.set_yticks([0, -1, -2, -3], ["1 point", "10 points", "100", "1,000"])
    right.tick_params(axis="y", length=0)
    right.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    right.set_title("A typical ring of each kind")
    right.grid(axis="y", visible=False)
    fig.tight_layout()
    save(fig, __file__, "points")


if __name__ == "__main__":
    use_style()
    circle()
    points()
