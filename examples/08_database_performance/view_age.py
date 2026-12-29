"""How old is the answer? Refresh a materialized view every four seconds and keep looking at it.

python -m view_age          # needs PostgreSQL with the big shop
"""

import os
import threading
import time

import psycopg

INTERVAL, LAST = 4, 8
VIEW = """
CREATE MATERIALIZED VIEW wall_screen AS
SELECT o.order_date AS day, count(DISTINCT o.order_id) AS orders, sum(i.quantity * i.unit_price_cents) AS cents
FROM orders AS o JOIN order_items AS i USING (order_id)
WHERE o.status <> 'cancelled' GROUP BY o.order_date;
CREATE UNIQUE INDEX ON wall_screen (day);
CREATE TABLE screen_age AS SELECT now() AS data_as_of"""


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)


def refresh(how, begin):
    with connect() as db:
        for moment in range(0, LAST + 1, INTERVAL):
            time.sleep(max(0, begin + moment - time.monotonic()))
            with db.transaction():
                db.execute(f"REFRESH MATERIALIZED VIEW {how} wall_screen")
                db.execute("UPDATE screen_age SET data_as_of = now()")  # when this transaction began


def watch(how):
    """Look at the view every tenth of a second: [when asked, how long it took, age of the data]."""
    with connect() as db:
        db.execute("DROP MATERIALIZED VIEW IF EXISTS wall_screen")
        db.execute("DROP TABLE IF EXISTS screen_age")
        db.execute(VIEW)
        begin = time.monotonic()
        job = threading.Thread(target=refresh, args=(how, begin))
        job.start()
        seen = []
        while (asked := time.monotonic()) < begin + LAST + 2.5:
            (age,) = db.execute(
                "SELECT extract(epoch FROM clock_timestamp() - max(data_as_of)) FROM wall_screen, screen_age"
            ).fetchone()
            seen.append((asked - begin, time.monotonic() - asked, float(age)))
            time.sleep(max(0, asked + 0.1 - time.monotonic()))
        job.join()
    return seen


def main():
    print("refresh every 4 s   looks   longest wait   oldest answer")
    curves = {}
    for name, how in (("plain", ""), ("concurrently", "CONCURRENTLY")):
        seen = curves[name] = watch(how)
        steady = [look for look in seen if look[0] > INTERVAL]
        print(
            f"{name:<18} {len(seen):6} {max(wait for _, wait, _ in seen):11.1f} s"
            f" {max(age for _, _, age in steady):13.1f} s"
        )
    print("\nage of the answer in seconds, asked every half second (a dot: no answer yet)")
    for name, seen in curves.items():
        ages = []
        for step in range(2 * (LAST + 2)):
            age = min(seen, key=lambda look: abs(look[0] - step / 2))[2]
            waits = any(a - 0.06 < step / 2 < a + w and w > 0.2 for a, w, _ in seen)
            ages.append("   ." if waits else f"{age:4.1f}")
        print(f"{name:<14}" + "".join(f" {age}" for age in ages))


if __name__ == "__main__":
    main()
