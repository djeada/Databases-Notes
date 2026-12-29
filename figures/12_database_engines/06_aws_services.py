"""Figure for the note on AWS: a server at a fixed price against a price for each request."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

# Dollars in us-east-1, official price lists, read on 29 December 2026
HOURS, SERVER, DISK = 730, 0.129, 0.23
READ, WRITE = 0.125e-6, 0.625e-6
TABLE = 200e6


def cost():
    rds = HOURS * SERVER + 20 * DISK
    rate = HOURS * 3600 * (READ / 2 + WRITE / 100)
    report = HOURS * 60 * TABLE / 4096 / 2 * READ
    print(f"RDS {rds:.2f}, DynamoDB at 6/s {6 * rate:.2f}, equal at {rds / rate:.0f}/s, report {report:.0f}")
    x = np.logspace(0, 4, 200)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.loglog(x, 0 * x + rds, color=C.blue, label="RDS, a small server with a standby")
    ax.loglog(x, rate * x, color=C.orange, label="DynamoDB, items by their key")
    ax.loglog(
        x, rate * x + report, color=C.orange, ls="--", lw=1.6, label="DynamoDB, with a report every minute"
    )
    ax.plot(6, 6 * rate, "o", color=C.orange)
    ax.annotate(
        "our shop: 6 reads per second,\n1.08 dollars", (6, 6 * rate), (9, 0.33), fontsize=10, va="center"
    )
    ax.plot(rds / rate, rds, "o", ms=11, mfc="none", mec=C.ink, mew=1.3)
    ax.annotate(f"{rds / rate:.0f} per second", (rds / rate, rds), (820, 48), fontsize=10)
    ax.set_xticks([1, 10, 100, 1000, 10000], ["1", "10", "100", "1,000", "10,000"])
    ax.set_yticks([0.1, 1, 10, 100, 1000], ["0.10", "1", "10", "100", "1,000"])
    ax.minorticks_off()
    ax.set(
        xlim=(1, 10000),
        ylim=(0.1, 4000),
        xlabel="reads per second, average of the month",
        ylabel="dollars per month",
    )
    ax.legend(loc="upper left", fontsize=10)
    save(fig, __file__, "cost")


if __name__ == "__main__":
    use_style()
    cost()
