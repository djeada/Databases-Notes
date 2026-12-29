"""Write 1,000 new customers through the mapper in four ways, and count the round trips.

python -m bulk
"""

import sys
import time
from pathlib import Path

from shop import Customer
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

sys.path.append(str(Path(__file__).resolve().parents[1] / "08_database_performance"))
from slow_network import slow_network

ROWS = 1000


def commit_each(session, people):
    for person in people:
        session.add(Customer(**person))
        session.commit()


def flush_each(session, people):
    for person in people:
        session.add(Customer(**person))
        session.flush()
    session.commit()


def add_all(session, people):
    session.add_all([Customer(**person) for person in people])
    session.commit()


def insert_rows(session, people):
    session.execute(insert(Customer), people)
    session.commit()


def main():
    print(f"{'':13}{'round trips':>11}{'1 ms away':>12}")
    for number, way in enumerate((commit_each, flush_each, add_all, insert_rows), 1):
        first = number * 100_000
        people = [
            {"customer_id": first + i, "name": f"Reader {i}", "email": f"{first + i}@example.com"}
            for i in range(ROWS)
        ]
        with slow_network(0.001) as line:
            engine = create_engine(line.url)
            with Session(engine) as session:
                session.connection()  # so that opening it is not counted
                before, start = line.round_trips, time.perf_counter()
                way(session, people)
                seconds = time.perf_counter() - start
            print(f"{way.__name__:13}{line.round_trips - before:11,}{seconds:10.2f} s")
            engine.dispose()


if __name__ == "__main__":
    main()
