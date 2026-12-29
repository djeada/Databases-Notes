"""Turn the PostgreSQL server on 127.0.0.1 into two independent ones that can follow each other.

python -m two_sites               # Berlin stays on 127.0.0.1, its copy Lisbon runs on 127.0.0.2
python -m two_sites stop          # stop Lisbon

Neither is a standby. The subscriptions that connect them are made in 03_multi_master_replication.md.
"""

import sys

from standby import PRIMARY, STANDBY, connect, run, start, stop

LISBON = "lisbon"


def create():
    with connect() as berlin:
        berlin.execute("ALTER SYSTEM SET wal_level = logical")  # rows can be read from the log
        berlin.execute("ALTER SYSTEM SET track_commit_timestamp = on")  # remembers who wrote a row
        berlin.execute("ALTER SYSTEM SET wal_retrieve_retry_interval = '500ms'")
    run("pg_ctl", "restart", "-w", "-l", "postgres.log")
    run("pg_basebackup", f"--dbname=host={PRIMARY}", f"--pgdata={LISBON}", "--checkpoint=fast")
    start(LISBON, STANDBY)


if __name__ == "__main__":
    if sys.argv[1:] == ["stop"]:
        stop(LISBON)
    else:
        create()
        print(f"Berlin runs on {PRIMARY}, Lisbon on {STANDBY}")
