"""Start a CockroachDB cluster on this computer, for as long as a "with" block lasts.

    with cluster(9, "--global") as connect:     # three regions with simulated distances
        session = connect(1)                    # a connection to node 1

It uses "cockroach demo", which keeps everything in memory. The program "cockroach" has to be in
the PATH. Tried with v26.4.1 from https://binaries.cockroachdb.com (compare the checksum).
"""

import contextlib
import os
import subprocess
import tempfile
import time
from pathlib import Path

import psycopg

FIRST_PORT = 26257


@contextlib.contextmanager
def cluster(nodes, *options):
    with tempfile.TemporaryDirectory() as folder:
        ready = Path(folder) / "url"
        quiet = {"HOME": folder, "COCKROACH_SKIP_ENABLING_DIAGNOSTIC_REPORTING": "true"}
        command = ["cockroach", "demo", "--insecure", "--no-example-database", "--nodes", str(nodes)]
        command += ["--cache", "64MiB", "--max-sql-memory", "64MiB", "--listening-url-file", ready]
        with open(Path(folder) / "log", "w") as log:
            server = subprocess.Popen(
                [*command, *options],
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=log,
                env={**os.environ, **quiet},
            )
        try:
            end = time.monotonic() + 60
            while not ready.exists():
                if server.poll() is not None or time.monotonic() > end:
                    raise RuntimeError((Path(folder) / "log").read_text())
                time.sleep(0.1)

            def connect(node=1, database="defaultdb"):
                address = f"postgresql://root@127.0.0.1:{FIRST_PORT + node - 1}/{database}"
                return psycopg.connect(address, autocommit=True, connect_timeout=10)

            connect.shell = server.stdin  # for commands such as \demo shutdown 2
            yield connect
        finally:
            server.terminate()
            server.wait(30)


def wait_for_copies(session, table, copies, patience=100):
    """Wait until each range of the table has this number of voting copies."""
    query = f"SELECT min(array_length(voting_replicas, 1)) FROM [SHOW RANGES FROM TABLE {table} WITH DETAILS]"
    end = time.monotonic() + patience
    while session.execute(query).fetchone()[0] < copies:
        if time.monotonic() > end:
            raise TimeoutError(f"{table} does not have {copies} copies")
        time.sleep(0.5)
