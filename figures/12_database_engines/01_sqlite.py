"""Figures for the note on SQLite."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/01_sqlite.md"
DURABILITY = ROOT / "notes/04_acid_properties_and_transactions/05_durability.md"


def page(ax, x, y, text="", color=C.gray, filled=False):
    ax.add_patch(
        plt.Rectangle(
            (x, y), 7, 6, facecolor=tint(color, 0.55 if filled else 0.1), edgecolor=color, lw=1.2, zorder=2
        )
    )
    ax.text(x + 3.5, y + 3, text, ha="center", va="center", fontsize=9, zorder=3)


def file(ax, x, y, name, pages):
    ax.text(x - 1.5, y + 3, name, ha="right", va="center", fontsize=9.5, family="monospace")
    for place, (text, color, filled) in enumerate(pages):
        page(ax, x + 8 * place, y, text, color, filled)


def journal():
    plain = ("", C.gray, False)
    old, new = ("old", C.blue, True), ("new", C.orange, True)
    fig, ax = canvas(9.2, 4.6, x=(-4, 128), y=(-4, 62))

    ax.text(-4, 59, "Rollback journal", fontsize=12, weight="bold")
    file(ax, 20, 47, "shop.db", [plain, plain, new, plain, plain])
    file(ax, 20, 35, "shop.db-journal", [old])
    arrow(ax, (37.5, 46.6), (27.6, 39), "1", offset=(-0.6, 1.8))
    ax.annotate(
        "", (39.5, 53.4), (39.5, 59), arrowprops={"arrowstyle": "-|>", "color": C.orange, "lw": 1.4}, zorder=4
    )
    ax.text(42, 57, "2", fontsize=9)
    ax.text(
        68,
        57.5,
        "1  The original page is copied into the journal.\n"
        "2  The new page is written over it.\n"
        "3  The journal is deleted. This is the commit.\n\n"
        "After a crash the old pages are put back.\n"
        "Readers need the page that is being written over,\n"
        "so the writer has to wait for them.",
        fontsize=9.5,
        va="top",
        linespacing=1.45,
    )

    ax.plot([-4, 128], [30, 30], color=C.light, lw=1)
    ax.text(-4, 25, "Write-ahead log", fontsize=12, weight="bold")
    file(ax, 20, 14, "shop.db", [plain, plain, old, plain, plain])
    file(ax, 20, 2, "shop.db-wal", [new])
    arrow(ax, (27.6, 6), (37.5, 13.6), "2", offset=(1.4, -1.6), linestyle="--")
    ax.annotate(
        "", (27.4, 3.6), (36, 3.6), arrowprops={"arrowstyle": "-|>", "color": C.orange, "lw": 1.4}, zorder=4
    )
    ax.text(32, 1.2, "1", fontsize=9, ha="center")
    ax.text(
        68,
        23.5,
        "1  The new page is appended to the log.\n"
        "    With the mark of the commit it counts.\n"
        "2  Later the checkpoint copies it into the database.\n\n"
        "After a crash the log is still there.\n"
        "Older readers go on reading the old page,\n"
        "so nobody has to wait.",
        fontsize=9.5,
        va="top",
        linespacing=1.45,
    )
    save(fig, __file__, "journal")


def writers():
    rows = re.findall(r"^ +(\d+) +([\d,]+) +[\d,]+ ms +[\d,]+ +[\d,]+ ms$", NOTE.read_text(), re.MULTILINE)
    sqlite = [[int(value.replace(",", "")) for value in row] for row in rows]
    rows = re.findall(r"^on +(\d+) +[\d.]+ +([\d,]+)$", DURABILITY.read_text(), re.MULTILINE)
    postgres = [[int(value.replace(",", "")) for value in row] for row in rows]
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    for data, color, name, shift in (
        (postgres, C.blue, "PostgreSQL", (1.12, 0)),
        (sqlite, C.orange, "SQLite", (1.15, 0)),
    ):
        ax.plot(*zip(*data), "o-", color=color)
        x, y = data[-1]
        ax.text(x * shift[0], y, f"{name}\n{y:,}", va="center", fontsize=10, color=C.ink)
    ax.set(xscale="log", xlim=(0.9, 130), ylim=(0, 23000), xlabel="connections that write at the same time")
    ax.set_xticks([1, 2, 4, 8, 16, 32, 64], [1, 2, 4, 8, 16, 32, 64])
    ax.xaxis.minorticks_off()
    ax.set_yticks([0, 5000, 10000, 15000, 20000], ["0", "5,000", "10,000", "15,000", "20,000"])
    ax.set_title("Commits per second, each waiting for the disk")
    save(fig, __file__, "writers")


if __name__ == "__main__":
    use_style()
    journal()
    writers()
