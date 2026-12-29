"""Make the MongoDB server on port 27017 the first of three, and be unkind to them.

python -m replica_set add            # start servers 2 and 3 (ports 27018 and 27019) and add them
python -m replica_set show           # who is primary
python -m replica_set kill 1         # kill -9, as if the power had failed
python -m replica_set start 1        # start it again with its old files
python -m replica_set wait 2         # until server 2 is primary
python -m replica_set follow 1       # until server 1 has taken over the history of the new primary
python -m replica_set stop 1 2 3

Every server is found through the file mongod.lock in its data folder, which holds its process id.
"""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import PyMongoError

FOLDERS = {1: "mongodata", 2: "server2", 3: "server3"}
SIGNALS = {"kill": signal.SIGKILL, "stop": signal.SIGTERM}


def address(number):
    return f"127.0.0.1:{27016 + number}"


def ask(number, command, wait=2000):
    """The answer of one server, no matter whether it is primary, or None if it does not answer."""
    client = MongoClient(address(number), directConnection=True, serverSelectionTimeoutMS=wait)
    try:
        return client.admin.command(command)
    except PyMongoError:
        return None
    finally:
        client.close()


def state(number):
    answer = ask(number, "replSetGetStatus", 500)
    return answer["members"][number - 1]["stateStr"] if answer and "members" in answer else "no answer"


def wait(condition):
    while not condition():
        time.sleep(0.1)


def follows(number):
    """A returning server may call itself a secondary for a moment before it takes back its own changes.
    It really follows when its last change comes from the present term, which began with the last election."""
    answers = {each: ask(each, "replSetGetStatus", 500) or {} for each in FOLDERS}
    term = max(answer.get("term", 0) for answer in answers.values())
    member = answers[number]["members"][number - 1] if "members" in answers[number] else {}
    return member.get("stateStr") == "SECONDARY" and member.get("optime", {}).get("t") == term


def start(number):
    Path(FOLDERS[number]).mkdir(exist_ok=True)
    options = ["--dbpath", FOLDERS[number], "--port", str(27016 + number), "--bind_ip", "127.0.0.1"]
    options += ["--replSet", "shop", "--wiredTigerCacheSizeGB", "0.25", "--logpath", f"server{number}.log"]
    options += ["--setParameter", "shutdownTimeoutMillisForSignaledShutdown=100"]
    nothing = subprocess.DEVNULL
    subprocess.Popen(["mongod", *options, "--logappend"], stdin=nothing, stdout=nothing, stderr=nothing)
    wait(lambda: ask(number, "ping"))


def add():
    for number in (2, 3):
        start(number)
    client = MongoClient(address(1), replicaSet="shop")
    for number in (2, 3):
        config = client.admin.command("replSetGetConfig")["config"]
        config["version"] += 1
        member = {"_id": number - 1, "host": address(number)}
        # server 3 stands in another building: it votes and holds a copy, but never becomes primary
        config["members"].append(member | ({"priority": 0} if number == 3 else {}))
        client.admin.command("replSetReconfig", config)
        wait(lambda number=number: state(number) == "SECONDARY")


def show():
    for number in FOLDERS:
        print(f"server {number}   {address(number)}   {state(number)}")


def send(action, number):
    process = int(Path(FOLDERS[number], "mongod.lock").read_text())
    entry = Path(f"/proc/{process}")
    os.kill(process, SIGNALS[action])
    wait(lambda: not entry.exists() or " Z " in (entry / "stat").read_text())


if __name__ == "__main__":
    action, *numbers = sys.argv[1:]
    if action in ("add", "show"):
        {"add": add, "show": show}[action]()
    for number in map(int, numbers):
        if action == "start":
            start(number)
        elif action == "wait":
            wait(lambda number=number: state(number) == "PRIMARY")
        elif action == "follow":
            wait(lambda number=number: follows(number))
        else:
            send(action, number)
