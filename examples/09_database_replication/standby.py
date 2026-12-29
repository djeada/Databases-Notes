"""Make a standby of the PostgreSQL server on 127.0.0.1 and start it on 127.0.0.2.

python -m standby                 # like the first section of 02_master_standby_replication.md
python -m standby --from 127.0.0.3 --name standby1        # over the road of slow_link.py
python -m standby stop
"""

import argparse
import os
import subprocess
import time

import psycopg

PRIMARY, STANDBY = "127.0.0.1", "127.0.0.2"


def run(*command):
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)}\n{done.stdout}{done.stderr}")


def connect(host=PRIMARY, **options):
    user, name = os.environ.get("PGUSER", "postgres"), os.environ.get("PGDATABASE", "postgres")
    return psycopg.connect(host=host, user=user, dbname=name, autocommit=True, **options)


def one(db, query, *parameters):
    return db.execute(query, parameters).fetchone()[0]


def create(name="standby1", source=PRIMARY, folder="standby", address=STANDBY):
    """Copy the primary, start the copy and wait until it receives the log."""
    link = f"host={source} application_name={name}"
    options = ["--write-recovery-conf", "--create-slot", f"--slot={name}", "--checkpoint=fast"]
    run("pg_basebackup", f"--dbname={link}", f"--pgdata={folder}", *options)
    start(folder, address)
    with connect() as db:
        query = "SELECT count(*) FROM pg_stat_replication WHERE application_name = %s AND state = 'streaming'"
        while not one(db, query, name):
            time.sleep(0.05)


def follow(source, name="standby1"):
    """Let the running standby fetch the log from another address, for example over slow_link.py."""
    query = "SELECT max(pid) FROM pg_stat_replication WHERE application_name = %s AND state = 'streaming'"
    with connect() as db, connect(STANDBY) as copy:
        before = one(db, query, name)
        link = f"host={source} user={db.info.user} application_name={name}"
        copy.execute(f"ALTER SYSTEM SET primary_conninfo = '{link}'")
        copy.execute("ALTER SYSTEM SET wal_retrieve_retry_interval = '100ms'")
        copy.execute("SELECT pg_reload_conf()")
        while one(db, query, name) in (before, None):
            time.sleep(0.05)


def start(folder="standby", address=STANDBY):
    run("pg_ctl", "start", "-w", "-D", folder, "-l", f"{folder}.log", "-o", f"-h {address} -k ''")


def stop(folder="standby", mode="fast"):
    run("pg_ctl", "stop", "-w", "-D", folder, "-m", mode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", nargs="?", choices=["create", "start", "stop"], default="create")
    parser.add_argument("--name", default="standby1")
    parser.add_argument("--from", dest="source", default=PRIMARY)
    options = parser.parse_args()
    if options.action == "create":
        create(options.name, options.source)
        print(f"{options.name} runs on {STANDBY} and follows {options.source}")
    else:
        {"start": start, "stop": stop}[options.action]()


if __name__ == "__main__":
    main()
