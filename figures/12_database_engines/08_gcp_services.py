"""Figure for the note on Google Cloud: a report every minute, charged by the bytes that it reads."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

# BigQuery, United States, price page read on 29 December 2026
PER_TIB, FREE_TIB, SLOT_HOUR = 6.25, 1, 0.04
MINUTES, TIB, LEAST = 730 * 60, 2**40, 10 * 2**20


def dollars(lines, share=1.0, times=MINUTES):
    read = np.maximum(lines * 3 * 8 * share, LEAST) * times / TIB
    return np.maximum(read - FREE_TIB, 0) * PER_TIB


def cost():
    shop, chain, slots = 1.74e6, 1e9, 50 * SLOT_HOUR * 730
    print(f"one report {chain * 24 / TIB * PER_TIB:.4f}, free reports of the shop {TIB / (shop * 24):.0f}")
    print(
        f"every minute: shop {dollars(shop):.2f}, chain {dollars(chain):.0f}, by month {dollars(chain, 1 / 36):.0f}"
    )
    print(
        f"small table {LEAST * MINUTES / TIB:.2f} TiB, hourly refresh {dollars(chain, 1, 730):.0f}, slots {slots:.0f}"
    )
    x = np.logspace(6, 10, 2000)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for share, style, label in (
        (1, "-", "reads three whole columns"),
        (1 / 36, "--", "reads one month of 36"),
    ):
        y = dollars(x, share)
        ax.loglog(x[y > 0], y[y > 0], style, color=C.orange, label=label)
        ax.plot(chain, dollars(chain, share), "o", color=C.orange)
    ax.axhline(slots, color=C.blue, label="50 slots, rented all month")
    ax.plot(shop, dollars(shop), "o", color=C.orange)
    ax.annotate("our shop, 4", (shop, dollars(shop)), (2.3e6, 2.9), fontsize=10, va="center")
    ax.annotate("the chain, 5,969", (chain, dollars(chain)), (8e8, 9500), fontsize=10, ha="right")
    ax.annotate("160", (chain, dollars(chain, 1 / 36)), (1.25e9, 105), fontsize=10)
    ax.set_xticks(
        [1e6, 1e7, 1e8, 1e9, 1e10], ["1 million", "10 million", "100 million", "1 billion", "10 billion"]
    )
    ax.set_yticks([1, 10, 100, 1000, 10000, 100000], ["1", "10", "100", "1,000", "10,000", "100,000"])
    ax.minorticks_off()
    ax.set(xlim=(1e6, 1e10), ylim=(1, 1e5), xlabel="order lines in the table", ylabel="dollars per month")
    ax.legend(loc="upper left", fontsize=10)
    save(fig, __file__, "cost")


if __name__ == "__main__":
    use_style()
    cost()
