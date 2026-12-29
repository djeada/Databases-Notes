"""A PostgreSQL server of our own, in a temporary folder inside the current one. It may be killed."""

import contextlib
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import psycopg


class Cluster:
    """with Cluster() as server: ... server.connect(), server.kill(), server.start()"""

    def __init__(self, **settings):
        self.settings = settings

    def __enter__(self):
        self.place = tempfile.TemporaryDirectory(dir=Path.cwd(), ignore_cleanup_errors=True)
        self.folder = Path(self.place.name)
        self.data = self.folder / "data"
        self.run("initdb", "--username=shop", "--auth=trust", "--no-sync")
        options = {"listen_addresses": "", "unix_socket_directories": self.folder, "log_timezone": "UTC"}
        with open(self.data / "postgresql.conf", "a") as file:
            file.writelines(f"{name} = '{value}'\n" for name, value in {**options, **self.settings}.items())
        self.start()
        return self

    def __exit__(self, *_):
        self.run("pg_ctl", "stop", "--mode=immediate")
        self.place.cleanup()

    def run(self, program, *arguments):
        environment = {**os.environ, "PGDATA": str(self.data)}
        subprocess.run([program, *arguments], env=environment, check=True, capture_output=True)

    def start(self):
        self.run("pg_ctl", "start", "--silent", f"--log={self.folder / 'log'}")

    def kill(self):
        """End all processes of this server at once, as a power cut would, but keep the files."""
        server = int((self.data / "postmaster.pid").read_text().split()[0])
        children = subprocess.run(["pgrep", "-P", str(server)], capture_output=True, text=True).stdout.split()
        processes = [server, *map(int, children)]
        for process in processes:
            with contextlib.suppress(ProcessLookupError):  # it may have ended with its parent
                os.kill(process, signal.SIGKILL)
        while any(Path(f"/proc/{process}").exists() for process in processes):
            time.sleep(0.01)

    def connect(self):
        return psycopg.connect(f"host={self.folder} user=shop dbname=postgres", autocommit=True)
