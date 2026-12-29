"""Copy the PostgreSQL server and set the transaction counter of the copy to just before its limit.

    python -m turn_the_clock 3       # room for 3 more transactions, copy on port 5433

A real server gets there after two billion transactions without a successful vacuum. This
program makes a copy with pg_basebackup, moves its counter with pg_resetwal and starts it.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

HALF, RESERVE = 2**31 - 1, 3_000_000  # the server stops 3 million transactions before the end
COPY, PORT = Path("old_server"), "5433"
STATUS = 256 * 1024 * 4  # transactions in one file of pg_xact, two bits for each


def run(*command):
    return subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True).stdout


def start():
    options = f"-p {PORT} -k {os.environ['PGHOST']} -c timezone=UTC -c log_timezone=UTC"
    # its output must not go into a pipe, or run() would wait for the end of the server
    subprocess.run(
        ["pg_ctl", "start", "--silent", "-D", COPY, "--log", "old_server.log", "--options", options],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def main(room):
    run("pg_basebackup", "--checkpoint=fast", "-D", COPY)
    start()
    run("pg_ctl", "stop", "--silent", "-D", COPY)
    oldest = int(re.search(r"oldestXID: +(\d+)", run("pg_controldata", COPY))[1])
    following = oldest + HALF - RESERVE - room
    run("pg_resetwal", f"--next-transaction-id={following}", COPY)
    # the server expects a file with the results of the transactions around this number
    (COPY / "pg_xact" / f"{following // STATUS:04X}").write_bytes(bytes(STATUS // 4))
    start()
    print(f"the next transaction has the number {following:,}")


if __name__ == "__main__":
    main(int(sys.argv[1]))
