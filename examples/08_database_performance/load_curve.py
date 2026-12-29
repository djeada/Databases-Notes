"""Raise the number of requests per second step by step until the server cannot follow.

python -m load_curve          # needs PostgreSQL with the big shop, and pgbench

Every request keeps one of the 8 connections for 5 to 15 ms.
"""

from pgbench_run import percentile, pgbench

SECONDS, CONNECTIONS, SCRIPT = 2, 8, "slow_page"


def main():
    times = pgbench(SCRIPT, SECONDS, "-c", CONNECTIONS)
    top = len(times) / SECONDS
    print(f"always busy: {top:,.0f} requests per second, {sum(times) / len(times):.1f} ms each")
    print("share    wanted   median       99%")
    for share in (10, 30, 50, 70, 80, 90, 100, 110):
        wanted = round(top * share / 100)
        times = pgbench(SCRIPT, SECONDS, "-c", CONNECTIONS, "-R", wanted)
        print(f"{share:>4}%{wanted:>10,}{percentile(times, 50):>6.1f} ms{percentile(times, 99):>7.1f} ms")


if __name__ == "__main__":
    main()
