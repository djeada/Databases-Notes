"""Measure the same thing again and again, and then a small improvement.

python -m same_twice          # needs PostgreSQL with the big shop, and pgbench

"plan every time" and "plan once" are the same query, without and with a prepared statement.
"""

import math
import statistics

from pgbench_run import pgbench

ROUNDS = 6


def speed(mode):
    return len(pgbench("order_page", 1, "-c", 1, "-M", mode))


def summary(name, runs):
    mean, spread = statistics.mean(runs), statistics.stdev(runs)
    error = spread / math.sqrt(len(runs))
    print(f"{name:<16}" + "".join(f"{run:>7,}" for run in runs) + f"{mean:>9,.0f} ± {2 * error:,.0f}")


def main():
    speed("simple")  # the first run warms everything up and does not count
    runs = {"plan every time": [], "the same again": [], "plan once": []}
    for _ in range(ROUNDS):  # take turns, so that a disturbance hits all of them
        runs["plan every time"].append(speed("simple"))
        runs["the same again"].append(speed("simple"))
        runs["plan once"].append(speed("prepared"))
    print("pages per second in runs of one second" + " " * 24 + "mean")
    for name, values in runs.items():
        summary(name, values)


if __name__ == "__main__":
    main()
