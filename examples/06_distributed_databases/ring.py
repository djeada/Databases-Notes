"""Four servers and a fifth: which keys move? Remainder, ring, highest score and slots compared.

python -m ring               # how the methods spread 100,000 baskets, and how many of them move
python -m ring points        # the ring with 1 to 1,000 points for each server, 2,000 rings each
python -m ring failure       # who gets the work of a server that dies
"""

import hashlib
import sys

import numpy as np

KEYS = [f"basket:{number}" for number in range(1, 100_001)]
SERVERS = ["cache1", "cache2", "cache3", "cache4", "cache5"]
CIRCLE = 2**64


def place(text):
    """A number from 0 to 2**64 - 1 that depends on every letter of the text."""
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")


def by_remainder(places, servers):
    return places % np.uint64(len(servers))


def by_ring(places, servers, points=100):
    """The first point at or after the key owns it; after the last point comes the first again."""
    ring = sorted((place(f"{server}/{n}"), i) for i, server in enumerate(servers) for n in range(points))
    positions = np.array([position for position, _ in ring], dtype=np.uint64)
    owners = np.array([owner for _, owner in ring])
    return owners[np.searchsorted(positions, places) % len(ring)]


def by_score(places, servers):
    """Every server gives every key a score, and the highest score wins."""
    mixed = [scramble(places ^ np.uint64(place(server))) for server in servers]
    return np.argmax(mixed, axis=0)


def scramble(x):
    """Turn similar numbers into very different ones (the finalizer of splitmix64)."""
    x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return x ^ (x >> np.uint64(31))


def by_slots(places, servers, slots=1024):
    """A table says who owns which slot. A new server gets an equal number of slots from each of the others."""
    table = np.arange(slots) % 4
    for new in range(4, len(servers)):
        for old in range(new):
            mine = np.flatnonzero(table == old)
            table[mine[: len(mine) - slots // len(servers)]] = new
    return table[places % np.uint64(slots)]


def counts(owners, n):
    return np.bincount(owners.astype(int), minlength=n)


def compare():
    places = np.array([place(key) for key in KEYS], dtype=np.uint64)
    print("method          baskets on each of four servers     moved to make room for a fifth")
    for name, method in {
        "remainder": by_remainder,
        "ring, 1 point": lambda p, s: by_ring(p, s, 1),
        "ring, 100": by_ring,
        "highest score": by_score,
        "1,024 slots": by_slots,
    }.items():
        four, five = method(places, SERVERS[:4]), method(places, SERVERS)
        sizes = " ".join(f"{size:7,}" for size in counts(four, 4))
        print(f"{name:14} {sizes} {np.count_nonzero(four != five):20,}")


def points(n=4, rings=2000):
    rng = np.random.default_rng(6)
    print("points per   spread of the shares    largest    share that a fifth server takes")
    print("server       formula   simulated      share       average    smallest    largest")
    for v in (1, 3, 10, 30, 100, 300, 1000):
        shares, taken = np.empty((rings, n)), np.empty(rings)
        for i in range(rings):
            position = rng.random((n + 1) * v)
            shares[i] = arcs(position[: n * v], np.arange(n * v) // v, n)
            taken[i] = arcs(position, np.arange((n + 1) * v) // v, n + 1)[n]
        formula = np.sqrt((n - 1) / (n * v + 1))
        measured = np.sqrt(np.mean((shares * n - 1) ** 2))
        low, high = taken.min(), taken.max()
        print(
            f"{v:6,}  {formula:11.1%} {measured:11.1%} {shares.max(axis=1).mean():10.1%}"
            f" {taken.mean():13.1%} {low:11.1%} {high:10.1%}"
        )


def arcs(position, owner, n):
    """How much of a circle of length 1 belongs to each owner."""
    order = np.argsort(position)
    length = np.diff(position[order], prepend=position[order[-1]] - 1)
    return np.bincount(owner[order], weights=length, minlength=n)


def failure():
    places = np.array([place(key) for key in KEYS], dtype=np.uint64)
    print("points     baskets on         1       2       3       4")
    for v in (1, 100):
        before = counts(by_ring(places, SERVERS[:4], v), 4)
        after = counts(by_ring(places, [SERVERS[0], *SERVERS[2:4]], v), 3)
        after = [after[0], 0, after[1], after[2]]
        for name, sizes in (("before", before), ("after", after)):
            print(f"{v:6}     {name:10}" + " ".join(f"{size:7,}" for size in sizes))


if __name__ == "__main__":
    {"points": points, "failure": failure}.get(sys.argv[-1], compare)()
