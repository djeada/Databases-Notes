"""Try five anomalies at every isolation level of PostgreSQL, MySQL or SQLite.

python -m anomalies          # with the variables that tools/run_examples.py sets for the engine

Two clients (psql, mysql or sqlite3) run the same steps. The table says how each attempt ends:
yes = the anomaly happened, no = the versions hid it, waited = a lock delayed the second session,
refused = one of the two got an error and has to start again.
"""

import os
import re
from pathlib import Path

from engines import MySQL, Postgres, Session, SQLite

LEVELS = ["READ UNCOMMITTED", "READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"]
PRICE = "SELECT 'answer', price_cents FROM products WHERE product_id = 10"
STOCK = "SELECT 'answer', stock FROM products WHERE product_id = 10"
OPEN = "SELECT 'answer', count(*) FROM orders WHERE customer_id = 3 AND status = 'open'"
NEW = "INSERT INTO orders VALUES ({}, 3, '2025-01-13', 'open')"
RESET = ["UPDATE products SET stock = 5, price_cents = 1500 WHERE product_id = 10"]
RESET += ["DELETE FROM orders WHERE order_id > 104"]

# steps of the sessions A and B, and what the numbers that A reads (and the last state) look like
# if the anomaly has happened
ANOMALIES = {
    "dirty read": (
        [
            ("B", "UPDATE products SET price_cents = 15 WHERE product_id = 10"),
            ("A", PRICE),
            ("B", "ROLLBACK"),
        ],
        lambda seen, last: seen == [15],
    ),
    "changed row": (
        [
            ("A", PRICE),
            ("B", "UPDATE products SET price_cents = 1600 WHERE product_id = 10"),
            ("B", "COMMIT"),
            ("A", PRICE),
        ],
        lambda seen, last: seen == [1500, 1600],
    ),
    "phantom": (
        [("A", OPEN), ("B", NEW.format(105)), ("B", "COMMIT"), ("A", OPEN)],
        lambda seen, last: seen == [1, 2],
    ),
    "lost update": (
        [
            ("A", STOCK),
            ("B", STOCK),
            ("A", "UPDATE products SET stock = 4 WHERE product_id = 10"),
            ("B", "UPDATE products SET stock = 3 WHERE product_id = 10"),
        ],
        lambda seen, last: last[0] == 3,
    ),
    "write skew": (
        [("A", OPEN), ("B", OPEN), ("A", NEW.format(105)), ("B", NEW.format(106))],
        lambda seen, last: last[1] == 3,
    ),
}


def engine():
    if "MYSQL_UNIX_PORT" in os.environ:
        found = MySQL(Path(os.environ["MYSQL_UNIX_PORT"]).parent)
        found.socket = os.environ["MYSQL_UNIX_PORT"]
        return found, "SET SESSION TRANSACTION ISOLATION LEVEL {}; START TRANSACTION;"
    if "PGHOST" in os.environ:
        return Postgres(os.environ["PGHOST"]), "BEGIN ISOLATION LEVEL {};"
    return SQLite(os.getcwd()), "BEGIN;"


def answers(output):
    return [int(number) for number in re.findall(r"answer\W+(\d+)", output)]


def attempt(sessions, begin, steps, happened):
    """Play the steps. A session that waits gets its next steps when the other one has finished."""
    for name in "AB":
        sessions[name].run(begin)
    todo = [*steps, ("A", "COMMIT")]
    if not {("B", "COMMIT"), ("B", "ROLLBACK")} & set(steps):
        todo.append(("B", "COMMIT"))
    seen, waited, refused = [], False, False
    while todo:
        ready = [step for step in todo if not sessions[step[0]].waiting]
        step = ready[0]
        todo.remove(step)
        output = sessions[step[0]].run(step[1] + ";", may_wait=True)
        waited |= output is None
        outputs = [(step[0], output or "")]
        for name in "AB":
            if sessions[name].waiting:
                outputs.append((name, sessions[name].read(0.3) or ""))
        for name, text in outputs:
            refused |= bool(re.search("error", text, re.IGNORECASE))
            seen += answers(text) if name == "A" else []
            if re.search("error", text, re.IGNORECASE):  # give up, so that the other one can go on
                sessions[name].run("ROLLBACK;")
                todo = [step for step in todo if step[0] != name]
    last = answers(sessions["A"].run(STOCK + "; " + OPEN + ";"))
    if happened(seen, last):
        return "yes"
    return "refused" if refused else "waited" if waited else "no"


def main():
    found, begin = engine()
    sessions = {name: Session(found, name) for name in "AB"}
    if isinstance(found, SQLite):
        for session in sessions.values():
            session.run("PRAGMA busy_timeout = 5000;")
    sessions["A"].run("INSERT INTO orders VALUES (104, 3, '2025-01-13', 'open');")
    print(f"{'':<18}" + "".join(f"{name:<13}" for name in ANOMALIES).rstrip())
    for level in LEVELS if "{}" in begin else ["(only one level)"]:
        line = f"{level:<18}"
        for steps, happened in ANOMALIES.values():
            sessions["A"].run("; ".join(RESET) + ";")
            line += f"{attempt(sessions, begin.format(level), steps, happened):<13}"
        print(line.rstrip())
    sessions["A"].run(RESET[0] + "; DELETE FROM orders WHERE order_id >= 104;")
    for session in sessions.values():
        session.close()


if __name__ == "__main__":
    main()
