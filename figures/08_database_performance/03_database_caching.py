"""Figures for the note on caching."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, use_style

NOTE = (ROOT / "notes/08_database_performance/03_database_caching.md").read_text()


def size():
    rows = re.findall(r"^ +(\d+) books +(\d+)% +(\d+)% +(\d+)% +(\d+)% +(\d+)%$", NOTE, re.MULTILINE)
    books, _, exact, lru, _, lfu = np.array(rows, dtype=float).T
    room = np.arange(1, 501)
    share = 1 / (room + 2)
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    ax.plot(room, 100 * np.cumsum(share) / share.sum(), color=C.gray, label="best possible")
    ax.plot(books, lfu, "o-", color=C.blue, label="Redis, least frequently used")
    ax.plot(books, exact, "o--", color=C.orange, lw=1.4, ms=5, label="least recently used, exact")
    ax.plot(books, lru, "o-", color=C.orange, label="Redis, least recently used")
    ax.legend(loc="lower right")
    ax.set(xlim=(0, 505), ylim=(0, 102), xlabel="pages that fit into the cache (the shop has 500 books)")
    ax.set_yticks(range(0, 101, 20), [f"{y}%" for y in range(0, 101, 20)])
    ax.set_title("Share of the views answered by the cache")
    save(fig, __file__, "size")


def race():
    old, new = re.search(r"^database: (\d+) +cache: (\d+)$", NOTE, re.MULTILINE).groups()[::-1]
    fig, ax = plt.subplots(figsize=(9, 2.7))
    visitor = [
        (2, 17, "nothing in\nthe cache", "work"),
        (17, 32, f"database:\n{old}", "work"),
        (32, 74, "builds the page", "idle"),
        (74, 92, f"stores {old}\nin the cache", "error"),
    ]
    editor = [
        (36, 51, f"price\n= {new}", "work"),
        (51, 61, "COMMIT", "commit"),
        (61, 73, "deletes\nthe entry", "work"),
    ]
    sessions(ax, {"Visitor": visitor, "Editor": editor}, 100, [(83, "wrong from now on")])
    save(fig, __file__, "race")


def stampede():
    counts = re.search(r"most queries running.*?\n(.*?)\n```", NOTE, re.DOTALL)[1]
    curves = {line.split()[0]: [int(n) for n in line.split()[1:]] for line in counts.splitlines()}
    crowd = curves["everybody_asks"]
    calm = np.maximum(curves["one_asks"], curves["old_answer_meanwhile"])
    left = np.arange(len(crowd)) / 4
    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    ax.bar(left, crowd, 0.23, align="edge", color=C.red, alpha=0.85)
    ax.bar(left, calm, 0.23, align="edge", color=C.blue)
    ax.axvline(1, color=C.gray, lw=1.2, ls="--")
    top = max(crowd) * 1.12
    ax.text(0.95, top * 0.93, "the entry\nexpires", ha="right", va="top", color=C.ink)
    peak = int(np.argmax(crowd))
    ax.text(left[peak] + 0.35, top * 0.955, "everybody asks", color=C.ink, va="center")
    ax.annotate(
        "with a lock:\none query",
        (1.02, 0.5),
        (0.95, top * 0.42),
        ha="right",
        color=C.ink,
        arrowprops={"arrowstyle": "-", "color": C.gray, "lw": 0.8},
    )
    ax.set(xlim=(0, len(crowd) / 4), ylim=(0, top), xlabel="seconds since the start of the test")
    ax.grid(axis="x", visible=False)
    ax.set_title("Queries that run at the same time")
    save(fig, __file__, "stampede")


if __name__ == "__main__":
    use_style()
    size()
    race()
    stampede()
