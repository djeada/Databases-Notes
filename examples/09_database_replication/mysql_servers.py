"""Start more MySQL servers beside the one on 127.0.0.1. They are empty and not connected yet.

python -m mysql_servers 1         # one more server, on 127.0.0.2
python -m mysql_servers 2         # and another one on 127.0.0.3
python -m mysql_servers stop 2    # stop server 2 properly
python -m mysql_servers kill 2    # as if its power had failed
"""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def start(number, data=None, socket=None):
    """A server with the files in the folder server<number> that listens on 127.0.0.<number>."""
    name, address = Path.cwd() / f"server{number}", f"127.0.0.{number}"
    command = ["mysqld", "--no-defaults", f"--datadir={data or name}"]
    if not data:
        subprocess.run([*command, "--initialize-insecure"], check=True, stderr=subprocess.DEVNULL)
    command += [f"--server-id={number}", f"--bind-address={address}", f"--report-host={address}"]
    command += [f"--socket={socket or f'{name}.sock'}", f"--pid-file={name}.pid", "--mysqlx=OFF"]
    command += ["--innodb-buffer-pool-size=64M"]
    with open(f"{name}.log", "w") as log:
        subprocess.Popen(command, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
    ping = ["mysqladmin", "--no-defaults", "-uroot", f"--host={address}", "ping"]
    while subprocess.run(ping, capture_output=True).returncode:
        time.sleep(0.2)


def stop(number, kind):
    file = Path(f"server{number}.pid")
    process = int(file.read_text())
    os.kill(process, kind)
    while Path(f"/proc/{process}").exists():
        time.sleep(0.1)
    file.unlink(missing_ok=True)


if __name__ == "__main__":
    action, *numbers = sys.argv[1:]
    if action in ("stop", "kill"):
        for number in numbers:
            stop(number, signal.SIGTERM if action == "stop" else signal.SIGKILL)
    else:
        for number in range(2, int(action) + 2):
            start(number)
            print(f"server {number} runs on 127.0.0.{number}")
