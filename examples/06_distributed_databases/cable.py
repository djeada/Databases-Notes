"""Three MongoDB servers in three cities, and a cable that can be pulled out.

python -m cable start
python -m cable berlin "stock(20, 'local')"      # somebody in Berlin asks the server there
python -m cable berlin "buy('Alice', 20, 1)"     # one server has to confirm the purchase
python -m cable cut berlin                       # nobody reaches Berlin any more, but Berlin is alive
python -m cable wait lisbon PRIMARY              # until the server there has this role
python -m cable mend berlin
python -m cable undone berlin                    # what this server has had to take back
python -m cable stop

Each server has a network of its own (a network namespace of Linux) with one virtual cable to a hub.
Needs Linux with unshare, nsenter and ip, but no special rights.
"""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

CITIES = {"berlin": 1, "lisbon": 2, "oslo": 3}

FUNCTIONS = """
function buy(customer, book, w) {
    try {
        const sale = db.products.updateOne({_id: book, stock: {$gte: 1}},
            {$inc: {stock: -1}, $push: {buyers: customer}}, {writeConcern: {w: w, wtimeout: 3000}})
        print(`${customer} buys ${book}: ${sale.modifiedCount ? "thank you" : "sold out"}`)
    } catch (e) { print(`${customer} buys ${book}: no success (${e.message})`) }
}
function stock(book, level) {
    try {
        const found = db.products.find({_id: book}).readConcern(level).maxTimeMS(1000).next()
        print(`${level}: stock ${found.stock}, sold to ${found.buyers.join(" and ") || "nobody"}`)
    } catch (e) { print(`${level}: no answer (${e.message})`) }
}
"""
WAIT = {
    "PRIMARY": "if (!db.hello().isWritablePrimary) quit(1);"
    "db.waiting.insertOne({}, {writeConcern: {w: 'majority', wtimeout: 9000}})",  # and the others follow it
    "SECONDARY": "if (!db.hello().secondary) quit(1)",
}
BOOKS = "{_id: 10, title: 'Database Basics', stock: 5, buyers: []}, {_id: 20, title: 'SQL Practice', stock: 1, buyers: []}"


def pid(name):
    return int(Path(f"{name}.pid").read_text())


def inside(name, *command):
    """The command, to be run in the network of a city or of the hub."""
    return ["nsenter", "-t", str(pid(name)), "-U", "-n", "--preserve-credentials", *map(str, command)]


def run(name, *command):
    subprocess.run(inside(name, *command), check=True)


def background(name, program, command):
    with open(f"{name}.log", "w") as log:
        process = subprocess.Popen(command, stdout=log, stderr=log, start_new_session=True)
    Path(f"{name}.pid").write_text(str(process.pid))
    while Path(f"/proc/{process.pid}/comm").read_text().strip() != program:  # nsenter and unshare come first
        time.sleep(0.02)


def start():
    background("hub", "sleep", ["unshare", "-r", "-n", "sleep", "100000"])
    run("hub", "ip", "link", "add", "hub", "type", "bridge")
    run("hub", "ip", "link", "set", "hub", "up")
    for city, number in CITIES.items():
        Path(city).mkdir()
        server = [
            "mongod",
            "--dbpath",
            city,
            "--bind_ip_all",
            "--replSet",
            "shop",
            "--wiredTigerCacheSizeGB",
            "0.25",
        ]
        background(city, "mongod", inside("hub", "unshare", "-n", *server))
        run("hub", "ip", "link", "add", f"cable{number}", "type", "veth", "peer", "eth0", "netns", pid(city))
        run("hub", "ip", "link", "set", f"cable{number}", "master", "hub", "up")
        run(city, "ip", "address", "add", f"10.0.0.{number}/24", "dev", "eth0")
        run(city, "ip", "link", "set", "eth0", "up")
        run(city, "ip", "link", "set", "lo", "up")
    # Berlin is the primary whenever possible, Lisbon takes its place, Oslo only keeps a copy
    members = ", ".join(
        f"{{_id: {number}, host: '10.0.0.{number}', priority: {3 - number}}}" for number in CITIES.values()
    )
    until("berlin", "db.version()")
    until("berlin", f"rs.initiate({{_id: 'shop', members: [{members}]}})")
    until("berlin", "if (!db.hello().isWritablePrimary) quit(1)")
    until(
        "berlin",
        "if (rs.status().members.some(m => m.stateStr != 'PRIMARY' && m.stateStr != 'SECONDARY')) quit(1)",
    )
    until("berlin", f"db.products.insertMany([{BOOKS}], {{writeConcern: {{w: 3}}}})")


def ask(city, script, quiet=False):
    address = f"mongodb://10.0.0.{CITIES[city]}/shop?directConnection=true"
    command = inside(city, "mongosh", "--quiet", "--norc", address, "--eval", FUNCTIONS + script)
    return subprocess.run(
        command, stdout=subprocess.DEVNULL if quiet else None, stderr=subprocess.STDOUT
    ).returncode


def until(city, script):
    for _ in range(120):
        if ask(city, script, quiet=True) == 0:
            return
        time.sleep(0.3)
    raise SystemExit(f"{city}: {script} has not worked")


def undone(city):
    import bson

    files = [file for file in Path(city, "rollback").glob("*/*.bson") if file.parent.name != "local.oplog.rs"]
    for document in sorted(
        (d for file in files for d in bson.decode_all(file.read_bytes())), key=lambda d: d["_id"]
    ):
        print(document)


def main():
    action, *words = sys.argv[1:]
    if action in CITIES:
        ask(action, words[0])
    elif action == "start":
        start()
    elif action in ("cut", "mend"):
        run("hub", "ip", "link", "set", f"cable{CITIES[words[0]]}", "down" if action == "cut" else "up")
    elif action == "wait":
        city, state = words
        until(city, WAIT[state])
    elif action == "undone":
        undone(words[0])
    elif action == "stop":
        for name in (*CITIES, "hub"):
            os.kill(pid(name), signal.SIGKILL)


if __name__ == "__main__":
    main()
