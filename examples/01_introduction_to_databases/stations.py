"""Measure how long a query stays at each station inside PostgreSQL, in microseconds (medians).

python -m stations

The settings log_parser_stats, log_planner_stats and log_executor_stats make the server report the
time that each station has needed. The last column is what the program sees, without these reports.
"""

import collections
import os
import re
import statistics
import time

import psycopg

QUERIES = {
    "Alice's last two orders": (
        "SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2",
        300,
    ),
    "one order with its books": (
        """SELECT o.order_date, c.name, i.quantity, p.title FROM orders AS o JOIN customers AS c USING (customer_id)
           JOIN order_items AS i USING (order_id) JOIN products AS p USING (product_id) WHERE o.order_id = 769903""",
        300,
    ),
    "orders in each month": ("SELECT date_trunc('month', order_date), count(*) FROM orders GROUP BY 1", 7),
}
SETTINGS = ("log_parser_stats", "log_planner_stats", "log_executor_stats")
ON = "; ".join(f"SET {setting} = on" for setting in SETTINGS) + "; SET client_min_messages = log"
OFF = "SET client_min_messages = notice; " + "; ".join(f"SET {setting} = off" for setting in SETTINGS)


def main():
    db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, cursor_factory=psycopg.ClientCursor)
    db.execute("SET max_parallel_workers_per_gather = 0")
    heard = []

    def listen(report):
        seconds = re.search(r"([\d.]+) s elapsed", report.message_detail or "")
        heard.append((report.message_primary.removesuffix(" STATISTICS"), float(seconds[1])))

    db.add_notice_handler(listen)
    print(f"{'':<26}{'syntax':>8}{'names':>8}{'plan':>8}{'execution':>11}{'program waits':>15}")
    for name, (query, repeats) in QUERIES.items():
        times = collections.defaultdict(list)
        for _ in range(repeats):
            start = time.perf_counter()
            db.execute(query).fetchall()
            times["PROGRAM"].append(1e6 * (time.perf_counter() - start))
            db.execute(ON)
            heard.clear()
            db.execute(query).fetchall()
            reports = heard.copy()
            db.execute(OFF)
            for station, seconds in reports:
                times[station].append(1e6 * seconds)
        at = {station: statistics.median(values) for station, values in times.items()}
        print(
            f"{name:<26}{at['PARSER']:>8,.0f}{at['PARSE ANALYSIS'] + at['REWRITER']:>8,.0f}"
            f"{at['PLANNER']:>8,.0f}{at['EXECUTOR']:>11,.0f}{at['PROGRAM']:>15,.0f}"
        )


if __name__ == "__main__":
    main()
