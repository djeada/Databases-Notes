"""The same question to Spark and to DuckDB, with more and more rows and two processor cores each.

python -m spark_or_duckdb 1 10 40      # so many times the order lines of the big shop

The Parquet file of the order lines is linked several times, so the files need no space, and they are all in
the memory of the operating system. The time is the better one of two runs.
"""

import os
import sys
import time

began = time.perf_counter()
import duckdb
from spark_shop import spark

QUESTION = """SELECT product_id, sum(quantity * unit_price_cents) AS turnover, count(*) AS lines
              FROM lines GROUP BY product_id ORDER BY turnover DESC LIMIT 3"""


def best(ask):
    times = []
    for _ in range(2):
        start = time.perf_counter()
        ask()
        times.append(time.perf_counter() - start)
    return min(times)


def main(sizes):
    duckdb.sql("SET threads = 2")
    spark.range(1).collect()
    print(f"Spark needs {time.perf_counter() - began:.1f} s to start")
    print("  million rows   DuckDB    Spark")
    for size in sizes:
        os.makedirs(f"lines{size}")
        for number in range(size):
            os.link("shop/order_items.parquet", f"lines{size}/{number}.parquet")
        spark.read.parquet(f"lines{size}").createOrReplaceTempView("lines")
        duckdb.sql(f"CREATE OR REPLACE VIEW lines AS FROM 'lines{size}/*.parquet'")
        rows = duckdb.sql("SELECT count(*) FROM lines").fetchall()[0][0]
        times = best(lambda: duckdb.sql(QUESTION).fetchall()), best(lambda: spark.sql(QUESTION).collect())
        print(f"{rows / 1e6:14.1f} {times[0]:6.2f} s {times[1]:6.2f} s")


if __name__ == "__main__":
    main([int(size) for size in sys.argv[1:]])
