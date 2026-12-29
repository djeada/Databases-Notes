"""Figure for the note on index maintenance: how full the pages are after a deletion."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md"
STATES = ["at first", "old orders deleted", "half a year later", "rebuilt"]


def fill():
    """The width of a panel is the size of the index, the height how full its pages are."""
    text = NOTE.read_text()
    fig, axes = plt.subplots(4, 2, figsize=(9.2, 5.6), sharex=True, sharey=True)
    for column, (index, title, color) in enumerate(
        (
            ("order_items_pkey", "primary key (order_id, line_number)", C.orange),
            ("items_product", "index on product_id", C.blue),
        )
    ):
        lines = re.findall(rf"^{index} +(\d+) MB +([\d ]+)$", text, re.MULTILINE)
        for row, state in enumerate(STATES):
            ax = axes[row, column]
            ax.grid(visible=False)
            if row >= len(lines):
                ax.axis("off")
                continue
            size, parts = int(lines[row][0]), [int(n) for n in lines[row][1].split()]
            width = size / len(parts)
            ax.barh(50, size, 100, color="#f3f3f3", zorder=1)
            ax.bar(
                [width * (i + 0.5) for i in range(len(parts))],
                parts,
                width * 0.94,
                color=tint(color, 0.85),
                zorder=2,
            )
            ax.text(size + 0.8, 50, f"{size} MB", va="center", fontsize=10)
            ax.set(xlim=(0, 56), ylim=(0, 100))
            ax.set_yticks([0, 50, 100], ["0", "50%", "100%"], fontsize=9)
            if column == 0:
                ax.set_ylabel(state.replace(" ", "\n", 1), rotation=0, ha="right", va="center", color=C.ink)
            if row == 0:
                ax.set_title(title, fontsize=11.5)
        last = axes[len(lines) - 1, column]
        last.tick_params(axis="x", labelbottom=True)
        last.set_xlabel("from the smallest to the largest value (width in MB)", fontsize=9.5)
    fig.align_ylabels()
    fig.tight_layout(h_pad=0.6)
    save(fig, __file__, "fill")


if __name__ == "__main__":
    use_style()
    fill()
