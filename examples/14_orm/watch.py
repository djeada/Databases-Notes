"""An engine that prints what it sends to the database, and counts it.

    from watch import engine, quiet

    with quiet() as sent:          # prints nothing and counts
        ...
    print(sent.statements, sent.rows, sent.values)

create_engine(url, echo=True) prints the same, with times and in long lines. To make it easy to read,
this program breaks the lines, writes the values into the statement and leaves out the type that
SQLAlchemy adds to each of them. (On the way to the server, statement and values stay separate.)
"""

import contextlib
import os
import re
import textwrap
import types

from psycopg import ClientCursor
from sqlalchemy import create_engine, event

engine = create_engine(os.environ["DATABASE_URL"])  # since SQLAlchemy 2.1 this means psycopg 3
counters = []
printing = True


def say(text):
    if printing:
        for line in text.splitlines():
            print(textwrap.fill(line, 96, initial_indent="    ", subsequent_indent="      "))


@event.listens_for(engine, "before_cursor_execute")
def statement(connection, cursor, text, values, context, many):
    text = re.sub(r"(%\(\w+\)s)::[A-Z]+", r"\1", text)
    every = values if many else [values]
    for one in every[:3] if printing else []:
        say(ClientCursor(cursor.connection).mogrify(text, one or None).replace("'::date", "'"))
    if len(every) > 3:
        say(f"... and {len(every) - 3} more like this")
    for sent in counters:
        sent.statements += len(every)


@event.listens_for(engine, "after_cursor_execute")
def answer(connection, cursor, text, values, context, many):
    for sent in counters:
        if cursor.description:
            sent.rows += cursor.rowcount
            sent.values += cursor.rowcount * len(cursor.description)


event.listen(engine, "begin", lambda connection: say("BEGIN"))
event.listen(engine, "commit", lambda connection: say("COMMIT"))
event.listen(engine, "rollback", lambda connection: say("ROLLBACK"))


@contextlib.contextmanager
def quiet():
    global printing
    sent, before = types.SimpleNamespace(statements=0, rows=0, values=0), printing
    counters.append(sent)
    printing = False
    try:
        yield sent
    finally:
        printing = before
        counters.remove(sent)
