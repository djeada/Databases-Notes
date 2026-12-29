"""Figures for the note on distributed SQL databases."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/14_distributed_sql.md"
ROUND_TRIP = 70  # milliseconds between two regions, as measured for a read in the note


def commit():
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 3.3), sharey=True)
    half = ROUND_TRIP / 2
    places = {"Europe": 2, "leader": 1, "": 0}
    for ax, region in zip(axes, (False, True), strict=True):
        wait = ROUND_TRIP if region else 3
        copy = "other region" if region else "copy nearby"
        for name, y in places.items():
            ax.axhline(y, color=C.light, lw=1.2, zorder=0)
            ax.text(-5, y, name or copy, ha="right", va="center", fontsize=10)
        arrow(ax, (0, 2), (half, 1), color=C.blue)
        ax.plot([half, half + wait], [1, 1], color=C.red, lw=5, solid_capstyle="butt")
        arrow(ax, (half, 1), (half + wait / 2, 0), color=C.orange)
        arrow(ax, (half + wait / 2, 0), (half + wait, 1), color=C.orange)
        arrow(ax, (half + wait, 1), (half + wait + half, 2), color=C.green)
        end = 2 * half + wait
        ax.text(end + 2, 2.12, f"about {round(end, -1):.0f} ms", fontsize=10.5, weight="bold", color=C.green)
        ax.text(half + wait + 4, 0.8, "the leader waits", fontsize=9.5, color=C.red)
        ax.set(xlim=(0, 185), ylim=(-0.35, 2.5), xlabel="milliseconds", yticks=[])
        ax.set_title("Survives a region" if region else "Survives a zone")
        ax.grid(visible=False)
        ax.spines["left"].set_visible(False)
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "commit")


def measured():
    text = NOTE.read_text()
    rows = re.findall(r"^survives a (zone|region) +(\S+-\S+) +(\d+) +(\d+) +(\d+)$", text, re.MULTILINE)
    trip = sorted(int(read) for _, region, read, _, _ in rows if region != "us-east1")[1]
    fig, (left, right) = plt.subplots(1, 2, figsize=(10.4, 3.4), width_ratios=(1.25, 1))
    for place, (goal, region, _, insert, _) in enumerate(rows):
        x = place + (goal == "region") * 0.6
        color = C.blue if goal == "zone" else C.orange
        left.bar(x, int(insert), width=0.7, color=tint(color, 0.6))
        left.text(x, int(insert) + 4, insert, ha="center", fontsize=10)
        left.text(x, -6, region.replace("-", "\n"), ha="center", va="top", fontsize=9)
    for trips in (1, 2):
        left.axhline(trips * trip, color=C.gray, lw=1, ls="--", zorder=0)
        left.text(
            -0.55, trips * trip + 3, f"{trips} round trip" + "s" * (trips > 1), fontsize=9, color=C.gray
        )
    left.text(1, 178, "survives a zone", ha="center", fontsize=10.5, color=C.blue)
    left.text(4.6, 178, "survives a region", ha="center", fontsize=10.5, color=C.orange)
    left.set(xticks=[], ylim=(0, 195), xlim=(-0.6, 6.2))
    left.set_title("Time of one INSERT (ms)", pad=12)

    for name, color, shift in (("counted up", C.red, -0.2), ("scattered", C.green, 0.2)):
        counts = [int(n) for n in re.search(rf"^{name} +(.*)$", text, re.MULTILINE)[1].split()]
        right.bar([n + shift for n in range(1, 9)], counts, width=0.38, color=tint(color, 0.65), label=name)
    right.set(xlabel="range", xticks=range(1, 9))
    right.legend(frameon=False, loc="upper left", fontsize=10)
    right.set_title("New orders in each range", pad=12)
    fig.tight_layout(w_pad=2.5)
    save(fig, __file__, "measured")


if __name__ == "__main__":
    use_style()
    commit()
    measured()
