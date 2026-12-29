"""Fill the disk of a small PostgreSQL server, watch what it says, and rescue it.

python -m full_disk data    # the disk of the tables is full
python -m full_disk log     # the disk of the write-ahead log is full

The "disks" are small file systems in memory. The program mounts them in a namespace of its own
(it needs unshare from util-linux), so nothing of the computer is touched and everything is gone
at the end. On each disk lies a file of 24 MB without any meaning, the ballast.
"""

import re
import subprocess
import sys
import tempfile

SETTINGS = {
    "data": ("size=130m", "size=300m", "max_wal_size = 1GB"),
    "log": (
        "size=300m",
        "size=90m",
        "min_wal_size = 8MB\nmax_wal_size = 40MB\narchive_mode = on\narchive_command = 'false'",
    ),
}
SCRIPT = """
mkdir {d}/data {d}/log
mount -t tmpfs -o {data} none {d}/data
mount -t tmpfs -o {log} none {d}/log
head -c 24M /dev/zero | tee {d}/data/ballast > {d}/log/ballast
initdb -D {d}/data/pg -X {d}/log/wal --wal-segsize=4 -A trust -U postgres > {d}/out
echo "{settings}
listen_addresses = ''
unix_socket_directories = '{d}'" >> {d}/data/pg/postgresql.conf
start() {{ pg_ctl -w -D {d}/data/pg -l {d}/messages start >> {d}/out 2>&1; }}
sql() {{ psql -h {d} -U postgres -d postgres -qAt -c "$1" 2>&1 | head -1; }}

start
sql "CREATE TABLE orders (order_id BIGINT, note TEXT)"
part=0 answer=
while [ -z "$answer" ]; do
    answer=$(sql "INSERT INTO orders SELECT n, repeat('x', 60) FROM generate_series(1, 10000) n")
    part=$((part + 1))
done
echo "INSERT:      $answer"
sleep 1
echo "SELECT:      $(sql "SELECT 'still possible' FROM orders LIMIT 1")"
[ {full} = data ] && echo "CHECKPOINT:  $(sql "CHECKPOINT")"
sleep 2
rm {d}/data/ballast {d}/log/ballast
sed -i "s/'false'/'true'/" {d}/data/pg/postgresql.conf
start
echo "(the ballast is thrown overboard, the cause repaired, the server started)"
sleep 2
sql "CHECKPOINT"
echo "SELECT:      $(sql "SELECT count(*) = ($part - 1) * 10000 FROM orders" | sed 's/^t$/all committed orders are there/')"
pg_ctl -D {d}/data/pg -m immediate stop >> {d}/out 2>&1
"""


def main(full):
    with tempfile.TemporaryDirectory() as folder:
        data, log, settings = SETTINGS[full]
        script = SCRIPT.format(full=full, d=folder, data=data, log=log, settings=settings)
        command = ["unshare", "--map-current-user", "--mount", "--keep-caps", "bash", "-c", script]
        done = subprocess.run(command, capture_output=True, text=True)
        text = (done.stdout + done.stderr).replace(folder, "/disk")
        print(re.sub(r"(xlogtemp|base/\d+/)\.?\d+", r"\1...", text).rstrip())


if __name__ == "__main__":
    main(sys.argv[1])
