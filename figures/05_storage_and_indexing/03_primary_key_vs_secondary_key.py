"""Figures for the note on primary keys and other keys."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/05_storage_and_indexing/03_primary_key_vs_secondary_key.md").read_text()
PRIMARY, ALTERNATE, FOREIGN = C.orange, C.blue, C.green
TABLES = (  # name, columns with width and colors, rows of examples/shop.sql
    (
        "customers",
        (("customer_id", 13, PRIMARY), ("name", 8, None), ("email", 21, ALTERNATE)),
        ((1, "Alice", "alice@example.com"), (2, "Bob", "bob@example.com"), (3, "Carol", "carol@example.com")),
    ),
    (
        "orders",
        (("order_id", 10, PRIMARY), ("customer_id", 13, FOREIGN), ("order_date", 13, None)),
        ((101, 1, "2025-01-10"), (102, 1, "2025-01-12"), (103, 2, "2025-01-12")),
    ),
    (
        "order_items",
        (
            ("order_id", 10, "both"),
            ("line_number", 13, PRIMARY),
            ("product_id", 12, FOREIGN),
            ("quantity", 10, None),
        ),
        ((101, 1, 10, 2), (101, 2, 20, 1), (102, 1, 10, 1), (103, 1, 20, 2)),
    ),
)
HIGH = 4


def kinds():
    fig, ax = plt.subplots(figsize=(11, 3.4))
    left, middle = 0, {}
    for table, columns, rows in TABLES:
        beside = sum(width for _, width, _ in columns[: 2 if table == "orders" else 1])  # clear of the arrows
        ax.text(left + beside, 13.2, table, fontsize=11.5, fontweight="bold", color=C.ink)
        for number, (name, width, kind) in enumerate(columns):
            color = PRIMARY if kind == "both" else kind or C.gray
            ax.add_patch(plt.Rectangle((left, 8), width, HIGH, facecolor=color, edgecolor="white", lw=1.5))
            if kind == "both":
                ax.add_patch(
                    plt.Rectangle((left, 8), width, 1.1, facecolor=FOREIGN, edgecolor="white", lw=1.5)
                )
            shift = 0.45 if kind == "both" else 0
            ax.text(left + width / 2, 10 + shift, name, ha="center", va="center", fontsize=8.8, color="white")
            for line, row in enumerate(rows):
                y = 8 - HIGH * (line + 1)
                face = tint(color, 0.16) if kind else "#f4f4f4"
                ax.add_patch(plt.Rectangle((left, y), width, HIGH, facecolor=face, edgecolor="white", lw=1.5))
                ax.text(
                    left + width / 2, y + 2, row[number], ha="center", va="center", fontsize=8.8, color=C.ink
                )
            middle[table, name] = left + width / 2
            left += width
        left += 5
    for start, end, y in (
        (("orders", "customer_id"), ("customers", "customer_id"), 17.3),
        (("order_items", "order_id"), ("orders", "order_id"), 19.8),
    ):
        x, target = middle[start], middle[end]
        ax.plot([x, x, target], [12.2, y, y], color=FOREIGN, lw=1.8)
        ax.annotate(
            "", (target, 12), (target, y + 0.1), arrowprops={"arrowstyle": "-|>", "color": FOREIGN, "lw": 1.8}
        )
        ax.text((x + target) / 2, y + 0.6, "refers to", fontsize=9, color=FOREIGN, ha="center")
    for name, color in (("primary key", PRIMARY), ("alternate key", ALTERNATE), ("foreign key", FOREIGN)):
        ax.plot([], [], "s", ms=10, color=color, label=name)
    ax.legend(loc="lower left", bbox_to_anchor=(0, -0.08), ncols=3, handletextpad=0.3)
    ax.set(xlim=(-0.5, left - 4.5), ylim=(-11, 22))
    ax.axis("off")
    save(fig, __file__, "kinds")


def cost():
    names = {"number": "integer", "big_number": "bigint", "uuid": "UUID", "email": "e-mail"}
    fig, axes = plt.subplots(1, 2, figsize=(9, 3), sharex=True, sharey=True)
    for ax, title, prefix, orders in (
        (axes[0], "PostgreSQL", r"^ ", 1_000_000),
        (axes[1], "MySQL", r"^\| by_", 250_000),
    ):
        for y, name in enumerate(reversed(names)):
            table, index = re.search(rf"{prefix}{name} +\| +(\d+) \| +(\d+)", NOTE, re.MULTILINE).groups()
            table, index = int(table) / orders, int(index) / orders
            ax.barh(y, table, 0.62, color=C.blue, label="table" if y == 0 else None)
            ax.barh(
                y, index, 0.62, left=table, color=C.orange, label="index on the customer" if y == 0 else None
            )
            ax.text(table + index + 2, y, f"{table + index:.0f}", va="center", fontsize=10)
        ax.set_yticks(range(4), [names[name] for name in reversed(names)])
        ax.tick_params(axis="y", length=0, labelcolor=C.ink, labelsize=10.5)
        ax.grid(axis="y", visible=False)
        ax.spines["left"].set_visible(False)
        ax.set(xlim=(0, 165), xlabel="bytes per order")
        ax.set_title(title)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", bbox_to_anchor=(0.5, 0), ncols=2)
    fig.tight_layout()
    save(fig, __file__, "cost")


if __name__ == "__main__":
    use_style()
    kinds()
    cost()
