"""Kill a Redis server that takes orders and count the confirmed orders that are gone.

python -m kill_redis              # three settings: what kill -9 costs, and when orders reach the disk

The program works on a server of its own, in a new folder inside the current one (so on a real disk).
"""

import random
import subprocess
import tempfile
import time
from pathlib import Path

import redis

SETTINGS = {
    "default": [],
    "everysec": ["--appendonly", "yes"],
    "always": ["--appendonly", "yes", "--appendfsync", "always"],
}


class Server:
    def __init__(self, folder, options):
        self.command = ["redis-server", "--port", "0", "--unixsocket", f"{folder}/own.sock"]
        self.command += ["--dir", folder, *options]
        self.folder = Path(folder)
        self.start()

    def start(self):
        with open(self.folder / "own.log", "a") as log:
            self.process = subprocess.Popen(self.command, stdout=log, stderr=log)
        while True:
            try:
                self.connect().ping()
                return
            except redis.ConnectionError:
                time.sleep(0.05)

    def connect(self):
        return redis.Redis(unix_socket_path=f"{self.folder}/own.sock", decode_responses=True)

    def kill(self):
        self.process.kill()
        self.process.wait()


def crash(server):
    """Take orders for a second, kill the server, and look what it still knows."""
    shop, confirmed = server.connect(), 0
    end = time.monotonic() + 1
    while time.monotonic() < end:
        confirmed = shop.incr("orders")
    server.kill()
    server.start()
    return confirmed, confirmed - int(server.connect().get("orders") or 0)


def time_to_disk(server, pause, orders=20):
    """Milliseconds from the confirmation of an order until its log entry is on the disk."""
    shop, dice, waits = server.connect(), random.Random(1), []
    for _ in range(orders):
        time.sleep(pause * dice.random())
        shop.incr("orders")
        start = time.monotonic()
        shop.waitaof(1, 0, 5000)
        waits.append(1000 * (time.monotonic() - start))
    return sorted(waits)


def main():
    print(f"{'appendfsync':<12}{'confirmed':>10}{'lost':>8}   on the disk after ... ms (20 orders)")
    for name, options in SETTINGS.items():
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            server = Server(folder, options)
            confirmed, lost = crash(server)
            pause = 1 if name == "everysec" else 0.05
            waits = " ".join(f"{wait:.0f}" for wait in time_to_disk(server, pause)) if options else "-"
            server.kill()
        print(f"{name:<12}{confirmed:>10,}{lost:>8,}   {waits}")


if __name__ == "__main__":
    main()
