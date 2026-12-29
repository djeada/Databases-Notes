"""A stand-in for the network between a program and its database.

    with slow_network(0.001) as line:            # each round trip takes 1 ms longer
        db = psycopg.connect(line.url)
        ...
        print(line.round_trips)

It passes the bytes on between a socket of its own and the socket of the PostgreSQL server
and keeps everything back for half of the round trip in each direction. A round trip is counted
whenever the program sends something after it has received an answer.
"""

import contextlib
import os
import queue
import socket
import tempfile
import threading
import time


class Line:
    def __init__(self, folder, delay):
        self.url = f"postgresql://{os.environ.get('PGUSER', '')}@/{os.environ['PGDATABASE']}?host={folder}"
        self.delay, self.round_trips, self.answered = delay, 0, True
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(f"{folder}/.s.PGSQL.5432")
        self.listener.listen(100)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                program, _ = self.listener.accept()
            except OSError:  # closed
                return
            server = socket.socket(socket.AF_UNIX)
            server.connect(f"{os.environ['PGHOST']}/.s.PGSQL.5432")
            self.carry(program, server, from_program=True)
            self.carry(server, program, from_program=False)

    def carry(self, source, target, from_program):
        underway = queue.SimpleQueue()

        def receive():
            while True:
                try:
                    data = source.recv(1 << 20)
                except OSError:
                    data = b""
                if data and from_program and self.answered:
                    self.round_trips += 1
                if data:
                    self.answered = not from_program
                underway.put((time.perf_counter() + self.delay, data))
                if not data:
                    return

        def deliver():
            while True:
                due, data = underway.get()
                time.sleep(max(0, due - time.perf_counter()))
                with contextlib.suppress(OSError):
                    if not data:
                        target.shutdown(socket.SHUT_WR)
                        return
                    target.sendall(data)

        for task in (receive, deliver):
            threading.Thread(target=task, daemon=True).start()


@contextlib.contextmanager
def slow_network(round_trip):
    with tempfile.TemporaryDirectory(prefix="line") as folder:
        line = Line(folder, round_trip / 2)
        try:
            yield line
        finally:
            line.listener.close()
