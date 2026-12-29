"""Load one day into the warehouse, let the job die after each of its steps, and start it again.

python -m crash_points                 # all ways of loading and all moments to die
python -m crash_points add 1           # one run that dies after its first step (0: it does not die)

The job runs in a process of its own, and it dies as in real life: from one moment to the next, without
closing its connection. PostgreSQL then takes back what was not committed.
"""

import os
import subprocess
import sys

import psycopg

DAY = "2025-10-14"
LINES = f"""SELECT o.order_date, i.order_id, i.line_number, i.product_id, i.quantity * i.unit_price_cents
            FROM orders AS o JOIN order_items AS i USING (order_id) WHERE o.order_date = '{DAY}' AND o.status = 'completed'"""
DELETE = f"DELETE FROM warehouse.sales WHERE day = '{DAY}'"
INSERT = f"INSERT INTO warehouse.sales {LINES}"
DONE = f"UPDATE warehouse.progress SET loaded_up_to = '{DAY}'"

WAYS = {  # the steps; what is not between BEGIN and COMMIT is committed at once
    "add": (INSERT, DONE),
    "add new keys": (f"{INSERT} ON CONFLICT DO NOTHING", DONE),
    "delete, add": (DELETE, INSERT, DONE),
    "replace": ("BEGIN", DELETE, INSERT, DONE, "COMMIT"),
}


def job(way, dies_after):
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        loaded = db.execute("SELECT loaded_up_to FROM warehouse.progress").fetchone()[0]
        if str(loaded) >= DAY:
            return  # nothing to do
        for number, step in enumerate(WAYS[way], 1):
            db.execute(step)
            if number == dies_after:
                os._exit(1)


def main():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:

        def lines():
            return db.execute("SELECT count(*) FROM warehouse.sales WHERE day = %s", (DAY,)).fetchone()[0]

        right = db.execute(f"SELECT count(*) FROM ({LINES}) AS lines").fetchone()[0]
        print(f"the day has {right:,} order lines")
        print("way            dies after   then in the warehouse   after the second run")
        for way, steps in WAYS.items():
            db.execute("ALTER TABLE warehouse.sales DROP CONSTRAINT IF EXISTS one_row_per_line")
            db.execute("TRUNCATE warehouse.sales")
            if way == "add new keys":
                db.execute(
                    "ALTER TABLE warehouse.sales ADD CONSTRAINT one_row_per_line UNIQUE (order_id, line_number)"
                )
            for number, step in enumerate(steps, 1):
                db.execute("TRUNCATE warehouse.sales")
                db.execute("UPDATE warehouse.progress SET loaded_up_to = '2025-10-13'")
                subprocess.run([sys.executable, "-m", "crash_points", way, str(number)])
                first = lines()
                subprocess.run([sys.executable, "-m", "crash_points", way, "0"], check=True)
                second = lines()
                verdict = "" if second == right else "   wrong"
                print(f"{way:<14} {step.split()[0]:<12} {first:21,} {second:22,}{verdict}")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        job(sys.argv[1], int(sys.argv[2]))
    else:
        main()
