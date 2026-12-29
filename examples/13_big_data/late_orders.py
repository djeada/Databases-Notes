"""One hour of orders from the shop's app, each with the time of the purchase and the time of its arrival.

    from late_orders import orders
    for bought, arrived in orders(): ...       # seconds after 12:00, sorted by the arrival

The orders are made up, with a fixed seed: 3,600 purchases at random moments. Nine out of ten arrive after
about a second. One in ten comes from a telephone with a bad connection and needs two minutes on average.
And from 12:22 to 12:27 the line to the shop is broken, and everything has to wait until it is repaired.
"""

import random

BROKEN, REPAIRED = 22 * 60, 27 * 60


def orders(count=3600, seed=12):
    rng = random.Random(seed)
    result = []
    for _ in range(count):
        bought = rng.uniform(0, 3600)
        arrived = bought + (rng.expovariate(1 / 120) if rng.random() < 0.1 else rng.lognormvariate(0, 0.5))
        if BROKEN <= arrived < REPAIRED:
            arrived = REPAIRED + rng.uniform(0, 5)
        result.append((bought, arrived))
    return sorted(result, key=lambda order: order[1])


def clock(seconds):
    return f"12:{int(seconds) // 60:02}" if seconds < 3600 else f"13:{int(seconds - 3600) // 60:02}"
