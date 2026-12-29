"""Figure for the comparison of partitioning and sharding."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/06_distributed_databases/04_partitioning_vs_sharding.md").read_text()
YEARS = {2023: 263588, 2024: 334222, 2025: 402190}  # orders, so that a part is as high as it is big
ALICE = 1  # her shard is number 2


def designs():
    fig, axes = plt.subplots(2, 4, figsize=(9.6, 5.2))
    titles = ("One table", "By year", "Four servers", "Four servers, by year")
    questions = ("Alice", "Christmas Eve")
    numbers = [
        re.search(rf"^.*{q}.*?  +(.+)$", NOTE, re.MULTILINE).group(1)
        for q in ("of Alice", "Christmas Eve 2025")
    ]
    for row, (question, line) in enumerate(zip(questions, numbers)):
        cells = re.split(r"\s{2,}", line.strip())
        for column, ax in enumerate(axes[row]):
            servers, by_year = (1, 4)[column > 1], column % 2 == 1
            color = (C.blue, C.orange)[row]
            for server in range(servers):
                width = 4 / servers
                bottom = 0
                for year, orders in (YEARS if by_year else {2025: 1e6}).items():
                    height = orders / 1e6 * 3
                    asked = (row == 1 or servers == 1 or server == ALICE) and (
                        row == 0 or not by_year or year == 2025
                    )
                    ax.add_patch(plt.Rectangle((server * width, bottom), width * (0.9 if servers > 1 else 1), height,
                                               fc=color if asked else tint(C.gray, 0.18), ec="none"))  # fmt: skip
                    if by_year:
                        ax.plot([server * width, server * width + width * (0.9 if servers > 1 else 1)],
                                [bottom, bottom], color="white", lw=3)  # fmt: skip
                        if column == 1:
                            text = "white" if asked else C.gray
                            ax.text(
                                2,
                                bottom + height / 2,
                                str(year),
                                ha="center",
                                va="center",
                                color=text,
                                fontsize=10,
                            )
                    bottom += height
            ax.set(xlim=(-0.1, 4.1), ylim=(-0.05, 3.05))
            ax.axis("off")
            ax.text(2, -0.32, cells[column].replace("x", "×") + " pages", ha="center", fontsize=10.5)
            if row == 0:
                ax.set_title(titles[column], fontsize=11.5, loc="center")
        axes[row][0].text(
            -0.45, 1.5, question, rotation=90, ha="center", va="center", fontsize=11.5, color=color
        )
    fig.tight_layout(h_pad=2.2, w_pad=1.5)
    save(fig, __file__, "designs")


if __name__ == "__main__":
    use_style()
    designs()
