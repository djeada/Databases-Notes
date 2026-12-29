"""The same report from the tables of the shop and from the star schema, each stored by rows and by columns.

python -m two_layouts                  # needs the star schema that the note has built

PostgreSQL stores by rows, and EXPLAIN counts the pages that it reads. For the columns the same tables
are copied into Parquet files. Linux counts the bytes that DuckDB reads from them, in the line "rchar"
of /proc/self/io.
"""

import os
import tempfile
from pathlib import Path

import duckdb
import psycopg

SHOP = ("orders", "order_items", "products")
STAR = ("star.fact_sales", "star.dim_date", "star.dim_product")
REPORTS = {
    "the shop's tables": """
        SELECT extract(year FROM o.order_date) AS year, p.price_cents < 3000 AS cheap,
               sum(i.quantity * i.unit_price_cents) AS cents
        FROM order_items AS i JOIN orders AS o USING (order_id) JOIN products AS p USING (product_id)
        WHERE o.status = 'completed' GROUP BY 1, 2""",
    "the star": """
        SELECT d.year, p.price_class, sum(f.turnover_cents) AS cents
        FROM star.fact_sales AS f JOIN star.dim_date AS d USING (day) JOIN star.dim_product AS p USING (product_key)
        GROUP BY d.year, p.price_class""",
}

# One thread, no cache, and no gap between two columns is read as well: so the bytes are the same in every run
SETTINGS = (
    "threads = 1",
    "async_threads = 1",
    "enable_external_file_cache = false",
    "parquet_prefetch_column_gap = 0",
)


def bytes_read():
    return int(Path("/proc/self/io").read_text().split()[1])


def to_parquet(db, table, folder):
    columns = db.execute(
        "SELECT attname, format_type(atttypid, NULL) FROM pg_attribute"
        " WHERE attrelid = %s::regclass AND attnum > 0 ORDER BY attnum",
        (table,),
    ).fetchall()
    types = {name: kind.replace("daterange", "text") for name, kind in columns}
    with (
        open(folder / "table.csv", "wb") as file,
        db.cursor().copy(f"COPY {table} TO STDOUT CSV HEADER") as rows,
    ):
        file.writelines(rows)
    duckdb.execute("SET threads = 1")  # so that the files are the same in every run
    duckdb.execute(
        f"COPY (FROM read_csv('{folder}/table.csv', columns = {types})) TO '{folder}/{table}.parquet'"
    )


def main():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db, tempfile.TemporaryDirectory(dir=".") as folder:
        db.execute("SET synchronize_seqscans = off")  # or a scan may begin in the middle of the table
        print("megabytes read      by rows   by columns")
        for table in SHOP + STAR:
            to_parquet(db, table, Path(folder))
        for name, report in REPORTS.items():
            plan = db.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {report}").fetchone()[0][0]["Plan"]
            pages = plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]
            for table in SHOP + STAR:
                report = report.replace(f" {table} ", f" '{folder}/{table}.parquet' ")
            with duckdb.connect() as columns:
                for setting in SETTINGS:
                    columns.execute(f"SET {setting}")
                before = bytes_read()
                columns.execute(report).fetchall()
                size = bytes_read() - before
            print(f"{name:<18} {pages * 8192 / 1e6:8.1f} {size / 1e6:12.1f}")


if __name__ == "__main__":
    main()
