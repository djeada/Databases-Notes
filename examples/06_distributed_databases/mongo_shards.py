"""A sharded MongoDB cluster on one computer: three shards, a server for the map, and a router.

python -m mongo_shards            # start it; the router listens on 127.0.0.1:27100
python -m mongo_shards load       # insert the orders of December 2025 from the big shop
python -m mongo_shards stop

Each shard is a replica set, here with a single member. In real life it has three.
"""

import csv
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pymongo

ROUTER = "127.0.0.1:27100"
SERVERS = {"config": 27101, "shard1": 27111, "shard2": 27112, "shard3": 27113}
PIDS = Path("mongo_shards.pids")


def server(name, *command):
    folder = Path(name)
    folder.mkdir(exist_ok=True)
    with open(f"{name}.log", "w") as log:
        process = subprocess.Popen(
            command, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True
        )
    with open(PIDS, "a") as file:
        file.write(f"{process.pid}\n")


def client(host):
    return pymongo.MongoClient(f"mongodb://{host}/?directConnection=true", serverSelectionTimeoutMS=30_000)


def start():
    for name, port in SERVERS.items():
        role = "--configsvr" if name == "config" else "--shardsvr"
        options = ["--dbpath", name, "--port", str(port), "--bind_ip", "127.0.0.1", "--replSet", name]
        server(name, "mongod", role, *options, "--wiredTigerCacheSizeGB", "0.25")
    for name, port in SERVERS.items():
        member = {"_id": 0, "host": f"127.0.0.1:{port}"}
        with client(f"127.0.0.1:{port}") as db:
            db.admin.command("replSetInitiate", {"_id": name, "members": [member]})
            while not db.admin.command("hello")["isWritablePrimary"]:
                time.sleep(0.1)
    server(
        "router",
        "mongos",
        "--configdb",
        f"config/127.0.0.1:{SERVERS['config']}",
        "--port",
        ROUTER.split(":")[1],
    )
    with client(ROUTER) as db:
        for name, port in list(SERVERS.items())[1:]:
            db.admin.command("addShard", f"{name}/127.0.0.1:{port}")


def load():
    with open("big_shop/orders.csv", newline="", encoding="utf-8") as file, client(ROUTER) as db:
        december = [
            {"_id": int(row[0]), "customer_id": int(row[1]), "order_date": row[2], "status": row[3]}
            for row in csv.reader(file)
            if row[2] >= "2025-12-01" and row[0] != "order_id"
        ]
        done = db.shop.orders.insert_many(december, ordered=False)
        print(f"{len(done.inserted_ids):,} orders inserted")


def stop():
    for pid in reversed(PIDS.read_text().split()):
        os.kill(int(pid), signal.SIGTERM)
    PIDS.unlink()


if __name__ == "__main__":
    {"load": load, "stop": stop}.get(sys.argv[-1], start)()
