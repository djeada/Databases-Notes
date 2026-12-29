"""Figures for the note on choosing a database."""

import math
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/07_choosing_database.md"
DURABILITY = ROOT / "notes/04_acid_properties_and_transactions/05_durability.md"


def growth():
    busiest = int(re.search(r"^ 20\d\d-\d\d-\d\d +\| +(\d+)$", NOTE.read_text(), re.MULTILINE)[1])
    speeds = re.findall(r"^on +(\d+) +[\d.]+ +([\d,]+)$", DURABILITY.read_text(), re.MULTILINE)
    speeds = {int(clients): int(speed.replace(",", "")) for clients, speed in speeds}
    now, limit = busiest * 0.1 / 3600, speeds[1]
    fig, ax = plt.subplots(figsize=(8.6, 3.7))
    years = np.array([0, 55])
    for factor, color, name in ((1.25, C.blue, "+25%"), (2, C.violet, "+100%"), (10, C.orange, "+900%")):
        reached = math.log(limit / now) / math.log(factor)
        ax.plot(years, now * factor ** years.astype(float), color=color)
        ax.plot(reached, limit, "o", color=C.red, zorder=4)
        ax.text(reached + 0.5, limit * 0.28, f"{reached:.0f} years", fontsize=10, color=C.red)
        half = reached * {1.25: 0.45, 2: 0.4, 10: 0.75}[factor]
        ax.text(half + 0.9, now * factor**half * 0.45, name, fontsize=10, color=color)
    for clients, name in ((1, "one connection"), (64, "64 connections")):
        ax.axhline(speeds[clients], color=C.gray, lw=1, ls="--", zorder=0)
        ax.text(29, speeds[clients] * 1.15, f"{name}: {speeds[clients]:,}", fontsize=9.5, color=C.gray)
    ax.set(yscale="log", ylim=(0.03, 200_000), xlim=(0, 55), xlabel="years from now")
    ax.set_yticks(
        [0.1, 1, 10, 100, 1000, 10_000, 100_000], ["0.1", "1", "10", "100", "1,000", "10,000", "100,000"]
    )
    ax.set_title("Orders per second in the busiest hour, by growth per year")
    fig.tight_layout()
    save(fig, __file__, "growth")


def answers():
    rows = re.findall(r"^(\w+) +(\d+) µs +(\d+) µs +(\d+ ms|-)$", NOTE.read_text(), re.MULTILINE)
    columns = [[float(row[i]) for row in rows] for i in (1, 2)]
    columns.append([float(row[3].split()[0]) * 1000 if row[3] != "-" else math.nan for row in rows])
    names = ("lookup\none order", "commit\none order", "report\n1.8 million lines")
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for x, times in enumerate(columns):
        best = np.nanmin(times)
        for y, time in enumerate(times):
            missing = math.isnan(time)
            share = 0 if missing else min(math.log10(time / best) / 2.3, 1)
            color = "white" if missing else tint(C.orange, 0.06 + 0.8 * share)
            ax.add_patch(plt.Rectangle((x, -y), 0.97, 0.92, facecolor=color, edgecolor=C.light))
            text = (
                "cannot do it"
                if missing
                else f"{time:,.0f} µs"
                if time < 1000
                else f"{time / 1000:,.{int(time < 100_000)}f} ms"
            )
            ax.text(x + 0.48, -y + 0.46, text, ha="center", va="center", fontsize=11)
        ax.text(x + 0.48, 1.08, names[x], ha="center", va="bottom", fontsize=10.5)
    for y, row in enumerate(rows):
        ax.text(-0.06, -y + 0.46, row[0], ha="right", va="center", fontsize=11, weight="bold")
    ax.set(xlim=(-0.75, 3), ylim=(-len(rows) + 0.95, 1.75))
    ax.axis("off")
    fig.tight_layout()
    save(fig, __file__, "answers")


if __name__ == "__main__":
    use_style()
    growth()
    answers()
