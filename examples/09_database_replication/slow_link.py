"""Slow roads between servers on one computer: everything that passes arrives late.

python -m slow_link 10            # 10 ms in each direction
python -m slow_link 10 --rate 5   # and at most 5 MB per second
python -m slow_link stop          # cut the cable

127.0.0.3 is the slow road to 127.0.0.1, and 127.0.0.4 is the one to 127.0.0.2.
"""

import argparse
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROADS = {"127.0.0.3": "127.0.0.1", "127.0.0.4": "127.0.0.2"}
PID = Path("slow_link.pid")


def carry(source, target, delay, rate):
    """Pass on the bytes in the same order, each piece after the delay."""
    on_the_way = queue.SimpleQueue()

    def deliver():
        while piece := on_the_way.get():
            arrival, data = piece
            time.sleep(max(0, arrival - time.monotonic()))
            try:
                target.sendall(data)
            except OSError:
                return
        target.close()

    threading.Thread(target=deliver, daemon=True).start()
    try:
        while data := source.recv(1 << 16):
            time.sleep(len(data) / rate)  # the road is busy for so long
            on_the_way.put((time.monotonic() + delay, data))
    except OSError:
        pass
    on_the_way.put(None)


def serve(entrance, port, delay, rate):
    with socket.create_server((entrance, port)) as server:
        while True:
            here, _ = server.accept()
            try:
                there = socket.create_connection((ROADS[entrance], port))
            except OSError:
                here.close()
                continue
            here.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            there.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for ends in ((here, there), (there, here)):
                threading.Thread(target=carry, args=(*ends, delay, rate), daemon=True).start()


def start(delay, port=5432, rate=None):
    """Run the roads in a process of their own and return when they are open."""
    command = [sys.executable, "-m", "slow_link", str(delay), "--port", str(port), "--stay"]
    command += ["--rate", str(rate)] if rate else []
    silent = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    PID.write_text(str(subprocess.Popen(command, start_new_session=True, **silent).pid))
    for entrance in ROADS:
        for _ in range(100):
            with socket.socket() as probe:
                if probe.connect_ex((entrance, port)) == 0:
                    break
            time.sleep(0.05)


def stop():
    if PID.exists():
        os.kill(int(PID.read_text()), signal.SIGKILL)
        PID.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("delay", help="milliseconds in one direction, or stop")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--rate", type=float, help="megabytes per second")
    parser.add_argument("--stay", action="store_true", help="run in this process")
    options = parser.parse_args()
    if options.delay == "stop":
        stop()
    elif options.stay:
        delay, rate = float(options.delay) / 1000, (options.rate or float("inf")) * 1e6
        for entrance in ROADS:
            threading.Thread(target=serve, args=(entrance, options.port, delay, rate)).start()
    else:
        start(options.delay, options.port, options.rate)
        print("\n".join(f"{road} is {options.delay} ms away from {end}" for road, end in ROADS.items()))


if __name__ == "__main__":
    main()
