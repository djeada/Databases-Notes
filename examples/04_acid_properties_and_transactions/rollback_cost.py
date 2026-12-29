"""Change more and more rows, take it back, and measure both.

python -m rollback_cost          # PostgreSQL or MySQL, whichever DATABASE_URL names

Both databases are driven through their own command line clients, which report the time
that each statement took. The table page_views gets 500,000 rows.
"""

import os
import re
import subprocess

ROWS = 500_000
MYSQL = os.environ.get("DATABASE_URL", "").startswith("mysql")
MAKE = "CREATE TABLE page_views (view_id INTEGER PRIMARY KEY, product_id INTEGER, seconds INTEGER);"
FILL = {
    False: f"INSERT INTO page_views SELECT n, 10, 5 FROM generate_series(1, {ROWS}) AS n;",
    True: f"SET cte_max_recursion_depth = {ROWS}; INSERT INTO page_views WITH RECURSIVE s (n) AS "
    f"(SELECT 1 UNION ALL SELECT n + 1 FROM s WHERE n < {ROWS}) SELECT n, 10, 5 FROM s;",
}[MYSQL]


def client(script):
    """The seconds that each statement of the script took."""
    if MYSQL:
        done = subprocess.run(
            ["mysql", "-uroot", "shop", "-vvv"], input=script, capture_output=True, text=True, check=True
        )
        return [float(s) for s in re.findall(r"\(([\d.]+) sec\)", done.stdout)]
    done = subprocess.run(
        ["psql", "-X", "-q"], input="\\timing on\n" + script, capture_output=True, text=True, check=True
    )
    return [float(ms) / 1000 for ms in re.findall(r"^Time: ([\d.]+) ms", done.stdout, re.MULTILINE)]


def main():
    client(f"DROP TABLE IF EXISTS page_views;\n{MAKE}\n{FILL}")
    print(f"{'rows changed':>12}{'UPDATE':>12}{'ROLLBACK':>12}")
    for rows in (1000, 10_000, 50_000, 100_000, 200_000, 500_000):
        change = f"UPDATE page_views SET seconds = seconds + 1 WHERE view_id <= {rows};"
        _, update, rollback = client(f"START TRANSACTION;\n{change}\nROLLBACK;")
        print(f"{rows:>12,}{update:>10.3f} s{rollback:>10.4f} s")


if __name__ == "__main__":
    main()
