"""Damage the file that a branch sends every night in seven ways, and see which checks notice it.

python -m broken_imports

The file holds the order lines of one real day of the big shop. The branch also sends control totals:
the number of lines and the turnover, as its own program has calculated them before writing the file.
"""

import csv
import io
import os

import psycopg

DAY, BEFORE = "2025-10-14", "2025-10-13"
COLUMNS = ("day", "order_id", "line_number", "product_id", "quantity", "unit_price_cents")
CHECKS = {  # each query counts what should not exist
    "key": """SELECT count(*) - count(DISTINCT (order_id, line_number)) FROM incoming""",
    "book": """SELECT count(*) FROM incoming LEFT JOIN products AS p USING (product_id)
               WHERE p.product_id IS NULL""",
    "day": f"SELECT count(*) FROM incoming WHERE day <> '{DAY}'",
    "price": "SELECT count(*) FROM incoming WHERE unit_price_cents NOT BETWEEN 300 AND 20000",
    "rows": f"""SELECT (count(*) NOT BETWEEN 0.7 * usual.lines AND 1.3 * usual.lines)::integer
                FROM incoming, (SELECT count(*) / 4.0 AS lines FROM orders JOIN order_items USING (order_id)
                WHERE order_date IN (date '{DAY}' - 7, date '{DAY}' - 14, date '{DAY}' - 21, date '{DAY}' - 28))
                AS usual GROUP BY usual.lines""",
    "totals": """SELECT count(*) FROM control_totals AS t, (SELECT count(*) AS lines,
                 sum(quantity * unit_price_cents) AS cents FROM incoming) AS i
                 WHERE (t.lines, t.cents) IS DISTINCT FROM (i.lines, i.cents)""",
}


def turnover(rows):
    return sum(row[4] * row[5] for row in rows)


def damages(today, yesterday):
    """Name, rows in the file, rows for which the branch has calculated its totals."""
    yield "nothing", today, today
    yield "sent only to 60%", today[: len(today) * 6 // 10], today
    twice = [row for row in today for _ in range(2)]
    yield "every line twice", twice, twice
    yield "file of the day before", yesterday, yesterday
    euros = [(*row[:5], round(row[5] / 100)) for row in today]
    yield "prices in euros", euros, euros
    yield "two columns swapped", [(*r[:2], r[4], r[3], r[2], r[5]) for r in today], today
    new = [(*row[:3], 5010 if row[3] == 20 else row[3], *row[4:]) for row in today]
    yield "a book we do not know", new, new
    fewer = [row for row in today if row[3] != 1090]
    yield "the bestseller missing", fewer, fewer


def main():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.execute(f"CREATE TEMP TABLE incoming ({', '.join(f'{c} INTEGER' for c in COLUMNS)})")
        db.execute("ALTER TABLE incoming ALTER day TYPE DATE USING NULL")
        db.execute("CREATE TEMP TABLE control_totals (lines BIGINT, cents BIGINT)")
        days = [
            db.execute(
                """SELECT order_date, order_id, line_number, product_id, quantity, unit_price_cents
                   FROM orders JOIN order_items USING (order_id) WHERE order_date = %s
                   ORDER BY order_id, line_number""",
                (day,),
            ).fetchall()
            for day in (DAY, BEFORE)
        ]
        print("what is wrong             turnover  " + "".join(f"{name:>8}" for name in CHECKS))
        for name, file, known in damages(*days):
            text = io.StringIO()
            csv.writer(text).writerows(file)
            db.execute("TRUNCATE incoming, control_totals")
            with db.cursor().copy("COPY incoming FROM STDIN CSV") as copy:
                copy.write(text.getvalue())
            db.execute("INSERT INTO control_totals VALUES (%s, %s)", (len(known), turnover(known)))
            found = [db.execute(query).fetchone()[0] for query in CHECKS.values()]
            cents = db.execute("SELECT sum(quantity * unit_price_cents) FROM incoming").fetchone()[0]
            print(f"{name:<24}{cents / 100:10,.0f}  " + "".join(f"{'ALARM' if n else '.':>8}" for n in found))


if __name__ == "__main__":
    main()
