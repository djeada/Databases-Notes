"""Figures for the way of a question through PostgreSQL."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/01_introduction_to_databases/03_database_management_systems_dbms_.md"
MILLION = 1_000_000


def ways():
    """What each of the three plans has to look at, on a line of all orders from the oldest to the newest."""
    text = NOTE.read_text()
    alice = [int(number) for number in re.search(r"^ \{([\d,]+)\}$", text, re.MULTILINE)[1].split(",")]
    plans = [
        ("read everything", (0, MILLION), "6,384 pages"),
        ("start with the newest,\nstop at Alice's second", (alice[-2], MILLION), "3,587 pages"),
        ("directory of the\ncustomers", None, "10 pages"),
    ]
    fig, ax = plt.subplots(figsize=(8.4, 2.9))
    for y, (name, part, pages) in enumerate(reversed(plans)):
        ax.barh(y, MILLION, height=0.42, color="#f1f1f1", edgecolor="#cfcfcf")
        if part:
            ax.barh(y, part[1] - part[0], left=part[0], height=0.42, color=tint(C.blue, 0.45))
        ax.plot(alice, [y] * 7, "o", color=C.orange, ms=7, mec="white", zorder=4)
        ax.text(-20_000, y, name, ha="right", va="center", fontsize=10)
        ax.text(MILLION + 20_000, y, pages, va="center", fontsize=10.5, weight="bold")
    ax.annotate(
        "Alice's seven orders", (alice[2], 0), (alice[2], -0.62), color=C.orange, ha="center", va="center"
    )
    ax.annotate(
        "", (alice[-2] + 15_000, 1.34), (MILLION, 1.34), arrowprops={"arrowstyle": "-|>", "color": C.gray}
    )
    ax.text(0, 2.42, "order 1", fontsize=9, color=C.gray)
    ax.text(MILLION, 2.42, "order 1,000,000", fontsize=9, color=C.gray, ha="right")
    ax.set(xlim=(-330_000, 1_190_000), ylim=(-0.8, 2.7))
    ax.axis("off")
    ax.set_title("Three ways to Alice's last two orders", x=0.217, ha="left")
    save(fig, __file__, "ways")


def stations():
    """The share of each station in the work of the server, read from the output in the note."""
    rows = re.findall(
        r"^(\S.+?) {2,}([\d,]+) +([\d,]+) +([\d,]+) +([\d,]+) +[\d,]+$", NOTE.read_text(), re.MULTILINE
    )
    names = ("syntax", "names", "plan", "execution")
    colors = (C.violet, C.aqua, C.orange, C.blue)
    fig, ax = plt.subplots(figsize=(8.4, 2.7))
    for y, (question, *times) in enumerate(reversed(rows)):
        times = [int(value.replace(",", "")) for value in times]
        left = 0
        for name, color, value in zip(names, colors, times):
            share = 100 * value / sum(times)
            ax.barh(
                y,
                share,
                left=left,
                height=0.55,
                color=color,
                edgecolor="white",
                label=name if y == 0 else None,
            )
            if share > 9:
                ax.text(
                    left + share / 2,
                    y,
                    f"{share:.0f}%",
                    ha="center",
                    va="center",
                    color="white",
                    weight="bold",
                )
            left += share
        total = sum(times)
        ax.text(
            101.5,
            y,
            f"{total:,} µs" if total < 10_000 else f"{total / 1000:,.0f} ms",
            va="center",
            fontsize=10,
        )
    ax.set_yticks(range(len(rows)), [row[0] for row in reversed(rows)])
    ax.tick_params(axis="y", length=0, labelsize=10.5, labelcolor=C.ink)
    ax.set(xlim=(0, 113), xticks=[])
    ax.grid(visible=False)
    ax.spines[:].set_visible(False)
    ax.legend(ncols=4, loc="lower left", bbox_to_anchor=(-0.01, -0.22), frameon=False)
    ax.set_title("Where the server spends its time")
    save(fig, __file__, "stations")


if __name__ == "__main__":
    use_style()
    ways()
    stations()
