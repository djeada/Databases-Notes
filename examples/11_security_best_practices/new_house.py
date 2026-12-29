"""Start a second PostgreSQL server on 127.0.0.2, of the next major version if there is one.

    python -m new_house [/usr/lib/postgresql/19/bin]      # empty, with the settings of the old one
    python -m new_house upgrade                           # pg_upgrade of a copy of the old one instead
    python -m new_house stop

Without a folder the program "postgres19" is looked for on the PATH; a link to it is enough. If there
is none, the new server has the version of the old one, and everything else stays the same.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ADDRESS, FOLDER = "127.0.0.2", "new_house"


def programs(folder=None):
    return Path(folder or Path(shutil.which("postgres19") or shutil.which("postgres")).resolve().parent)


def run(*command):
    done = subprocess.run(list(map(str, command)), capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(map(str, command))}\n{done.stdout}{done.stderr}")
    return done.stdout


def create(new):
    run(new / "initdb", f"--pgdata={FOLDER}", "--username=shop", "--auth=trust", "--locale=C.UTF-8")
    with open(f"{FOLDER}/postgresql.conf", "a") as file:
        file.write(f"listen_addresses = '{ADDRESS}'\nunix_socket_directories = ''\ntimezone = 'UTC'\n")
        file.write("wal_level = logical\nmax_wal_size = '4GB'\n")


def start(new):
    run(new / "pg_ctl", "start", "--wait", f"--pgdata={FOLDER}", f"--log={FOLDER}.log")


def upgrade(new):
    """Copy the old server as a base backup, so that it can go on, and convert the copy."""
    old = Path(shutil.which("postgres")).resolve().parent
    run("pg_basebackup", "--pgdata=old_copy", "--checkpoint=fast")
    options = ["-w", "--pgdata=old_copy", "--log=old_copy.log"]
    run(old / "pg_ctl", "start", *options, "-o", f"-h {ADDRESS} -k ''")  # finish the recovery
    run(old / "pg_ctl", "stop", *options)
    begin = time.perf_counter()
    create(new)
    folders = [
        "--old-datadir=old_copy",
        f"--new-datadir={FOLDER}",
        f"--old-bindir={old}",
        f"--new-bindir={new}",
    ]
    run(new / "pg_upgrade", *folders, "--username=shop", "--link", f"--socketdir={os.getcwd()}")
    start(new)
    print(f"pg_upgrade --link and start: {time.perf_counter() - begin:.0f} s")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else None
    if action == "stop":
        run(programs() / "pg_ctl", "stop", f"--pgdata={FOLDER}", "--mode=fast")
        shutil.rmtree(FOLDER)
    elif action == "upgrade":
        upgrade(programs())
    else:
        create(programs(action))
        start(programs(action))
        print(
            run("psql", f"--host={ADDRESS}", "--dbname=postgres", "-Atc", "SELECT version()").split(" on ")[0]
        )
