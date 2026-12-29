"""Figure for the note on hardening: security holes closed per release."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

# https://www.postgresql.org/support/security/, read on December 29, 2026:
# entries whose "fixed in" names the release, and those of them with PR:N (no login necessary)
HOLES = {"18.1": (2, 1), "18.2": (5, 1), "18.3": (0, 0), "18.4": (11, 4), "18.6": (28, 6), "18.7": (52, 5)}
DATES = ["Nov 2025", "Feb 2026", "Feb 2026", "May 2026", "Aug 2026", "Nov 2026"]


def holes():
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    for i, (total, no_login) in enumerate(HOLES.values()):
        ax.bar(i, no_login, color=C.red, width=0.62, label="no login necessary" if i == 0 else None)
        ax.bar(
            i,
            total - no_login,
            bottom=no_login,
            color=C.blue,
            width=0.62,
            label="login necessary" if i == 0 else None,
        )
        ax.text(i, total + 1, str(total), ha="center", fontsize=10.5, weight="bold")
    ax.set_xticks(range(len(HOLES)), [f"{name}\n{date}" for name, date in zip(HOLES, DATES, strict=True)])
    ax.set_ylabel("security holes closed")
    ax.set_ylim(0, 60)
    ax.legend(loc="upper left", frameon=False)
    save(fig, __file__, "holes")


if __name__ == "__main__":
    use_style()
    holes()
