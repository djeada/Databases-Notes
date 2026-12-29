"""Figures for the note on data lakes."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/13_big_data/04_data_lakes_and_lakehouses.md").read_text()


def layouts():
    rows = re.findall(r"MB\nanswer: .*\n +([\d,]+) files? opened, ([\d,]+) requests, ([\d,]+) bytes", NOTE)
    files, requests, size = ([int(row[k].replace(",", "")) for row in rows] for k in range(3))
    names = [
        "one file",
        "a folder for\neach month",
        "a folder for\neach day",
        "a folder for each\nbook and month",
    ]
    names = [f"{name}\n({number:,} file{'s' * (number > 1)})" for name, number in zip(names, files)]
    fig, axes = plt.subplots(1, 2, figsize=(7.8, 3.6), sharey=True, layout="constrained")
    for ax, values, color, title in (
        (axes[0], [value / 1e6 for value in size], C.blue, "MB fetched"),
        (axes[1], requests, C.orange, "requests"),
    ):
        ax.hlines(range(4), 0.1, values, color=C.light, lw=1.5)
        ax.plot(values, range(4), "o", color=color, ms=9)
        for place, value in enumerate(values):
            ax.text(
                value * (1.25 if ax is axes[0] else 1.8),
                place,
                f"{value:,.1f}" if ax is axes[0] else f"{value:,}",
                va="center",
                fontsize=10,
            )
        ax.set_xscale("log")
        ax.set_title(title, fontsize=11.5)
        ax.minorticks_off()
        ax.grid(axis="y", visible=False)
    axes[0].set_xlim(1, 160)
    axes[0].set_xticks([1, 10, 100], ["1", "10", "100"])
    axes[1].set_xlim(5, 1500000)
    axes[1].set_xticks([10, 1000, 100000], ["10", "1,000", "100,000"])
    axes[0].set_yticks(range(4), names, color=C.ink, fontsize=10)
    axes[0].set_ylim(3.5, -0.5)
    save(fig, __file__, "layouts")


def versions():
    entries = re.findall(
        r"^ (\d) (\w+) +([+-].*)$", NOTE.split("\nsecond attempt: ")[1].split("```")[0], re.MULTILINE
    )
    assert len(entries) == 4
    what = {
        "0": "first half\nwritten",
        "1": "second half\nadded",
        "2": "Alice corrects\na price",
        "3": "Bob deletes a\ncustomer's lines",
    }
    fig, ax = canvas(7.4, 3.5, x=(-9, 100), y=(0, 47))
    letters = sorted(set(re.findall(r"\+(\w)", NOTE.split("\nsecond attempt: ")[1].split("```")[0])))
    current = set()
    for column, (version, _, changes) in enumerate(entries):
        x = 24 * column
        before = set(current)
        for sign, letter in re.findall(r"([+-])(\w)", changes):
            current = current | {letter} if sign == "+" else current - {letter}
        ax.text(x + 9, 43, f"version {version}", ha="center", fontsize=11.5, weight="bold", color=C.ink)
        ax.text(x + 9, 37, what[version], ha="center", va="center", fontsize=9.5, color=C.gray)
        ever = set(re.findall(r"\+(\w)", " ".join(entry[2] for entry in entries[: column + 1])))
        for row, letter in enumerate(letters):
            if letter not in ever:
                continue
            y, live = 26 - row * 7.5, letter in current
            color = (C.green if letter not in before else C.blue) if live else C.light
            ax.add_patch(
                plt.Rectangle(
                    (x, y),
                    18,
                    5.6,
                    fc=tint(color, 0.25) if live else "white",
                    ec=color,
                    lw=1.3,
                    ls="-" if live else "--",
                )
            )
            ax.text(
                x + 9,
                y + 2.6,
                f"file {letter}",
                ha="center",
                va="center",
                fontsize=10,
                color=C.ink if live else C.gray,
            )
    ax.text(45, -1.5, "green: new in this version, blue: taken over, dashed: still in the folder, but no longer in the table",
            ha="center", fontsize=9.5, color=C.gray)  # fmt: skip
    save(fig, __file__, "versions")


if __name__ == "__main__":
    use_style()
    layouts()
    versions()
