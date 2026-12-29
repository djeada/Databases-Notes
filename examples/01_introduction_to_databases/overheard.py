"""Print the messages that travel between a program and PostgreSQL for one query.

python -m overheard
"""

import os
import re
import tempfile

import psycopg
from psycopg import pq

QUERY = "SELECT order_id, order_date FROM orders WHERE customer_id = 1 ORDER BY order_id DESC LIMIT 2"


def main():
    db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, cursor_factory=psycopg.ClientCursor)
    with tempfile.TemporaryFile("w+") as file:
        db.pgconn.trace(file.fileno())  # a feature of libpq, the library that talks to the server
        db.pgconn.set_trace_flags(pq.Trace.SUPPRESS_TIMESTAMPS)
        db.execute(QUERY)
        db.pgconn.untrace()
        file.seek(0)
        for line in file:
            sender, size, message, details = [*line.rstrip().split("\t", 3), ""][:4]
            if message == "RowDescription":
                details = ", ".join(re.findall(r'"(\w+)"', details))
            print(
                f"{'client' if sender == 'F' else 'server'}  {message:<16}{size:>4} bytes  {details.strip()}"
            )


if __name__ == "__main__":
    main()
