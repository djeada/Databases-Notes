"""Delete a customer and look for the email address in every place where the shop may still have it.

python -m what_remains

Expects the table audit of the note, so that the deletion is recorded there.
"""

import os
import subprocess
from pathlib import Path

import psycopg

DATA = Path(os.environ["PGDATA"])
ADDRESS = "carol@books.example"


def places(db, last_night):
    def file(name):
        db.execute("CHECKPOINT")  # write the pages in memory to the files
        path = db.execute("SELECT pg_relation_filepath(%s)", [name]).fetchone()[0]
        return ADDRESS.encode() in (DATA / path).read_bytes()

    def found(query):
        return db.execute(query, [f"%{ADDRESS}%"]).fetchone()[0]

    return {
        "SELECT": found("SELECT count(*) > 0 FROM customers WHERE email LIKE %s"),
        "file of the table": file("customers"),
        "file of the index": file("customers_email_key"),
        "statistics of the planner": found(
            "SELECT count(*) > 0 FROM pg_stats WHERE histogram_bounds::text LIKE %s"
        ),
        "audit trail": found("SELECT count(*) > 0 FROM audit WHERE audit::text LIKE %s"),
        "write-ahead log": any(
            ADDRESS.encode() in part.read_bytes() for part in (DATA / "pg_wal").glob("0*")
        ),
        "dump of last night": ADDRESS.encode() in last_night,
    }


def main():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        db.execute("ANALYZE customers")
        last_night = subprocess.run(["pg_dump"], capture_output=True, check=True).stdout
        states = {"before": places(db, last_night)}
        for name, statement in (
            ("DELETE", "DELETE FROM customers WHERE customer_id = 3"),
            ("VACUUM", "VACUUM customers"),
            ("ANALYZE", "ANALYZE customers"),
            ("VACUUM FULL", "VACUUM FULL customers"),
        ):
            db.execute(statement)
            states[name] = places(db, last_night)
        print(f"{'':<27}" + "".join(f"{state:<9}" for state in states).rstrip())
        for place in states["before"]:
            cells = "".join(f"{'found' if state[place] else '-':<9}" for state in states.values())
            print(f"{place:<27}{cells}".rstrip())


if __name__ == "__main__":
    main()
