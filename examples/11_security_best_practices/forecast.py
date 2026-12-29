"""How many orders will come, and when is the disk full?

python -m forecast          # needs PostgreSQL with the big shop

Two models are fitted to the orders per day: one grows by the same number every day, the other
by the same percentage. December (until the 23rd) gets a term of its own in both.
"""

import datetime
import os
from itertools import pairwise

import numpy as np
import psycopg

LIMITS = 400_000_000, 500_000_000  # bytes


def load():
    with psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop")) as db:
        days = db.execute("SELECT order_date, count(*) FROM orders GROUP BY 1 ORDER BY 1").fetchall()
        size = db.execute("SELECT pg_database_size(current_database())").fetchone()[0]
        tables = "pg_total_relation_size('orders') + pg_total_relation_size('order_items')"
        per_order = db.execute(f"SELECT ({tables})::float / (SELECT count(*) FROM orders)").fetchone()[0]
    return days[0][0], np.array([orders for _, orders in days], float), size, per_order


def rows(first, start, stop):
    """One row per day: a constant, the number of the day, and 1 on the days before Christmas."""
    days = [first + datetime.timedelta(n) for n in range(start, stop)]
    season = [day.month == 12 and day.day <= 23 for day in days]
    return np.column_stack([np.ones(stop - start), np.arange(start, stop), season])


def fit(x, orders, percent=False):
    """The coefficients and the standard deviation of a day around the curve."""
    beta = np.linalg.lstsq(x, np.log(orders) if percent else orders, rcond=None)[0]
    curve = np.exp(x @ beta) if percent else x @ beta
    return beta, np.sqrt(np.sum((orders - curve) ** 2) / (len(orders) - 3))


def total(x, beta, percent=False):
    return np.sum(np.exp(x @ beta) if percent else x @ beta)


def error_of_total(x, future, sigma):
    """Standard error of the sum over future days: their own noise and that of the coefficients."""
    s = future.sum(axis=0)
    return sigma * np.sqrt(len(future) + s @ np.linalg.inv(x.T @ x) @ s)


def full_on(first, start, room, beta, percent=False, spread=None):
    """The first day on which the orders since `start` exceed the room."""
    future = rows(first, start, start + 4000)
    sums = np.cumsum(np.exp(future @ beta) if percent else future @ beta)
    if spread:
        x, sigma = spread
        sums += 1.96 * np.array([error_of_total(x, future[:n], sigma) for n in range(1, 4001)])
    return first + datetime.timedelta(int(start + np.argmax(sums > room)))


def main():
    first, orders, size, per_order = load()
    n = len(orders)
    print("fitted to 2023 and 2024, compared with 2025")
    past, future, real = rows(first, 0, 731), rows(first, 731, n), orders[731:].sum()
    for name, percent in (("same number per day", False), ("same percentage", True)):
        beta, sigma = fit(past, orders[:731], percent)
        guess = total(future, beta, percent)
        print(f"  {name:<20} off by {sigma:4.1f} per day in the past, forecast {guess:9,.0f}", end="")
        print(f" +- {1.96 * error_of_total(past, future, sigma):5,.0f}" if not percent else "")
    print(f"  {'what happened':<20} {real:55,.0f}")

    x = rows(first, 0, n)
    line, sigma = fit(x, orders)
    curve, _ = fit(x, orders, percent=True)
    print(f"\nsame number:     {line[0]:.0f} + {line[1]:.4f} * day, and {line[2]:.0f} more before Christmas")
    start, growth, season = np.exp(curve)
    print(
        f"same percentage: {start:.0f} * {growth:.6f} ^ day, and {season:.2f} times as many before Christmas"
    )
    print("\norders in         2023     2024     2025     2026     2027     2028")
    ends = [0, 365, 731, 1096, 1461, 1826, 2192]
    seen = [orders[a:b].sum() for a, b in pairwise(ends[:4])]
    for name, beta, percent in (("same number", line, False), ("same percentage", curve, True)):
        years = [total(rows(first, a, b), beta, percent) for a, b in pairwise(ends[3:])]
        print(f"{name:<15}" + "".join(f"{value:9,.0f}" for value in seen + years))
    print(f"\n{size / 1e6:.0f} MB now, {per_order:.0f} bytes per order    400 MB       500 MB")
    for name, beta, percent, more in (
        ("same number per day", line, False, 0),
        ("same percentage", curve, True, 0),
        ("same number, 100 bytes more", line, False, 100),
    ):
        rooms = [(limit - size) / (per_order + more) for limit in LIMITS]
        dates = [full_on(first, n, room, beta, percent) for room in rooms]
        print(f"{name:<32}" + "   ".join(map(str, dates)))
    room = (LIMITS[1] - size) / per_order
    early, late = (full_on(first, n, room, line, spread=(x, s)) for s in (sigma, -sigma))
    print(f"95% interval of the first line, 500 MB: {early} to {late}")


if __name__ == "__main__":
    main()
