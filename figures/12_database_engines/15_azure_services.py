"""Figure for the note on Azure: a database that may sleep against one that is always there."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

# Azure SQL Database, General Purpose, Gen5, East US, Azure Retail Prices API, read on 29 December 2026
PROVISIONED, SERVERLESS = 0.304434, 0.521758
DAYS, IDLE, BUSY = 730 / 24, 2.05 / 3, 2


def cost():
    server = PROVISIONED * 730
    idle, busy = (v * SERVERLESS * DAYS for v in (IDLE, BUSY))
    print(f"server {server:.0f}, idle hour {IDLE * SERVERLESS:.3f}, 9 h {9 * idle:.0f}, 24 h {24 * idle:.0f}")
    print(
        f"equal at {server / idle:.1f} h idle and {server / busy:.1f} h busy, free {100000 / IDLE / 3600:.0f} h a month"
    )
    print(f"16 min per hour {6.4 * idle:.0f}, 26 min {10.4 * idle:.0f}, once a night {26 / 60 * idle:.1f}")
    hours = np.linspace(0, 24, 100)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.plot(hours, busy * hours, "--", color=C.orange)
    ax.plot(hours, idle * hours, color=C.orange)
    ax.axhline(server, color=C.blue)
    for hour, text, x, y in ((9, "the office, 98", 9.5, 78), (24, "never asleep, 260", 23.5, 285)):
        ax.plot(hour, idle * hour, "o", color=C.orange, clip_on=False, zorder=4)
        ax.text(x, y, text, fontsize=10, ha="left" if hour == 9 else "right", va="center")
    for hour, x in ((server / busy, 7.4), (server / idle, 20.9)):
        ax.plot(hour, server, "o", ms=11, mfc="none", mec=C.ink, mew=1.3)
        ax.text(x, server - 24, f"{hour:.1f} h", fontsize=10)
    ax.text(14.4, 420, "serverless,\nboth processors busy", color=C.orange, va="center")
    ax.text(14.4, 128, "serverless, nearly idle", color=C.orange, va="center")
    ax.text(9.5, 238, "provisioned, two processors", color=C.blue, va="center")
    ax.set(xlim=(0, 24), ylim=(0, 500), xticks=range(0, 25, 3))
    ax.set(xlabel="hours awake per day", ylabel="dollars per month")
    save(fig, __file__, "cost")


if __name__ == "__main__":
    use_style()
    cost()
