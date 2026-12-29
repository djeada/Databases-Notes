"""How much memory does MySQL need? Restart it with different buffer pools and count misses.

    python -m buffer_pool          # needs the big shop

For each size the server answers 20,000 lookups to fill the memory and 20,000 more that are
counted: first for orders of all years, then only for orders of the last month. A miss is a
page of 16 kB that had to be read from the disk.
"""

import os
import random
import shutil
import subprocess
import time
from pathlib import Path

LOOKUPS, ORDERS, LAST_MONTH = 20_000, 1_000_000, 945_021
FOLDER = Path(os.environ["MYSQL_UNIX_PORT"]).parent


def mysql(statements):
    command = ["mysql", "--no-defaults", "-uroot", "-N", "-B", "shop"]
    return subprocess.run(command, input=statements, capture_output=True, text=True, check=True).stdout


def restart(megabytes):
    """Stop the server that runs and start it on the same files with another buffer pool."""
    subprocess.run(["mysqladmin", "--no-defaults", "-uroot", "shutdown"], check=True)
    while Path(os.environ["MYSQL_UNIX_PORT"] + ".lock").exists():
        time.sleep(0.1)
    options = [
        f"--datadir={FOLDER / 'mysqldata'}",
        f"--socket={os.environ['MYSQL_UNIX_PORT']}",
        f"--innodb-buffer-pool-size={megabytes}M",
        "--innodb-buffer-pool-load-at-startup=OFF",
        "--innodb-buffer-pool-dump-at-shutdown=OFF",
        "--mysqlx=OFF",
        "--bind-address=127.0.0.1",
        "--default-time-zone=+00:00",
    ]
    with open(FOLDER / "mysql.log", "a") as log:
        subprocess.Popen([shutil.which("mysqld"), "--no-defaults", *options], stdout=log, stderr=log)
    ping = ["mysqladmin", "--no-defaults", "-uroot", "ping"]
    while subprocess.run(ping, capture_output=True).returncode:
        time.sleep(0.1)


def misses(first, last, rng):
    """Pages read from the disk during 20,000 lookups, after as many to fill the memory."""

    def lookups():
        return "".join(
            f"DO (SELECT sum(quantity) FROM order_items WHERE order_id = {rng.randint(first, last)});\n"
            for _ in range(LOOKUPS)
        )

    count = "SHOW GLOBAL STATUS LIKE 'Innodb_buffer_pool_reads';\n"
    before, after = mysql(lookups() + count + lookups() + count).splitlines()
    return int(after.split()[1]) - int(before.split()[1])


def main():
    print("buffer pool     misses per 100 lookups")
    print("                all orders   last month")
    for megabytes in (16, 32, 64, 128):
        restart(megabytes)
        rng = random.Random(megabytes)
        everything, recent = misses(1, ORDERS, rng), misses(LAST_MONTH, ORDERS, rng)
        print(f"{megabytes:>8} MB {100 * everything / LOOKUPS:>14.1f} {100 * recent / LOOKUPS:>12.1f}")


if __name__ == "__main__":
    main()
