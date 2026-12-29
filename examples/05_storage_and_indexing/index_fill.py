"""Let two indexes on UUID keys grow and look now and then how full their leaf pages are.

python -m index_fill          # needs PostgreSQL 18 (for uuidv7) with the extension pgstattuple

One table gets random keys, the other keys that grow with time. The random keys come from md5,
which looks as random as gen_random_uuid() and gives the same numbers in every run.
"""

import os

import psycopg

KEYS = {"random_keys": "md5(n::text)::uuid", "growing_keys": "uuidv7()"}


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("CREATE EXTENSION IF NOT EXISTS pgstattuple")
    for table in KEYS:
        db.execute(f"DROP TABLE IF EXISTS {table}")
        db.execute(f"CREATE UNLOGGED TABLE {table} (id UUID PRIMARY KEY)")
    print(f"{'':>9}  {'random keys':>18}  {'growing keys':>18}")
    print(f"{'rows':>9}  {'leaves':>9}{'full':>9}  {'leaves':>9}{'full':>9}")
    before, rows = 0, 5000
    while rows < 2_000_000:
        line = f"{rows:>9}"
        for table, key in KEYS.items():
            db.execute(f"INSERT INTO {table} SELECT {key} FROM generate_series({before + 1}, {rows}) AS n")
            query = f"SELECT leaf_pages, avg_leaf_density FROM pgstatindex('{table}_pkey')"
            leaves, density = db.execute(query).fetchone()
            line += f"  {leaves:>9}{density:>8.1f}%"
        print(line)
        before, rows = rows, rows * 8 // 5


if __name__ == "__main__":
    main()
