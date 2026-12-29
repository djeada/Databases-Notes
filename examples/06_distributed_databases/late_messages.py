"""Three copies tell each other what has changed, and the messages are late.

python -m late_messages baskets    # Alice changes her basket on two devices
python -m late_messages counters   # 1,000 sales are counted in three cities
python -m late_messages sessions   # what 10,000 customers see of their own changes

A message is under way for 10 ms on average (exponentially distributed), so messages overtake each other.
"""

import heapq
import itertools
import random
import sys

CITIES = ("Berlin", "Lisbon", "Oslo")
DELAY = 10


class Network:
    def __init__(self, seed, twice=0.0):
        self.dice, self.twice = random.Random(seed), twice
        self.now, self.waiting, self.number = 0.0, [], itertools.count()

    def send(self, receive, message):
        """Deliver the message later, and sometimes a second time, as after a lost confirmation."""
        for _ in range(2 if self.dice.random() < self.twice else 1):
            arrival = self.now + self.dice.expovariate(1 / DELAY)
            heapq.heappush(self.waiting, (arrival, next(self.number), receive, message))

    def run(self, until=float("inf")):
        while self.waiting and self.waiting[0][0] <= until:
            self.now, _, receive, message = heapq.heappop(self.waiting)
            receive(message)
        if until < float("inf"):
            self.now = until


class Copy:
    """The copy of one value in one city. The subclasses say what is sent and how it is merged."""

    def __init__(self, network, group):
        self.network, self.group, self.me = network, group, len(group)
        group.append(self)

    def tell(self, message):
        for other in self.group:
            if other is not self:
                self.network.send(other.receive, message)


def three(kind, network):
    group = []
    for _ in CITIES:
        kind(network, group)
    return group


# ---- baskets


class LastWriter(Copy):
    """Everybody keeps the value with the latest time. If two times are equal, the city decides."""

    time, value = (0.0, -1), frozenset({30})

    def change(self, add=(), remove=()):
        self.time, self.value = (self.network.now, self.me), (self.value | set(add)) - set(remove)
        self.tell((self.time, self.value))

    def receive(self, message):
        if message[0] > self.time:
            self.time, self.value = message

    def show(self):
        return str(sorted(self.value))


def knows(a, b):
    """Has the version with the vector a seen everything that b has seen?"""
    return all(x >= y for x, y in zip(a, b))


class Versions(Copy):
    """Everybody keeps all versions that have not seen each other."""

    versions = (((0, 0, 0), frozenset({30})),)

    def change(self, add=(), remove=()):
        vector = [max(counts) for counts in zip(*(vector for vector, _ in self.versions))]
        vector[self.me] += 1
        basket = frozenset().union(*(basket for _, basket in self.versions))
        self.versions = ((tuple(vector), (basket | set(add)) - set(remove)),)
        self.tell(self.versions[0])

    def receive(self, message):
        if not any(knows(vector, message[0]) for vector, _ in self.versions):
            old = [version for version in self.versions if not knows(message[0], version[0])]
            self.versions = tuple(sorted([*old, message], key=lambda version: version[0], reverse=True))

    def show(self):
        return "  and  ".join(f"{list(vector)} {sorted(basket)}" for vector, basket in self.versions)


class Tags(Copy):
    """Each adding gets a number of its own, and removing means these numbers. Merging joins the sets."""

    added, removed = frozenset({(30, "start")}), frozenset()

    def change(self, add=(), remove=()):
        self.added |= {(book, (self.me, len(self.added))) for book in add}
        self.removed |= {tag for book, tag in self.added if book in remove}
        self.tell((self.added, self.removed))

    def receive(self, message):
        self.added, self.removed = self.added | message[0], self.removed | message[1]

    def show(self):
        return str(sorted({book for book, tag in self.added if tag not in self.removed}))


def baskets():
    ways = (("the last writer wins", LastWriter), ("version vectors", Versions), ("numbered additions", Tags))
    for title, kind in ways:
        network = Network(seed=1)
        berlin, lisbon, oslo = group = three(kind, network)
        print(title)
        berlin.change(add=[10])
        network.run(until=1)
        lisbon.change(add=[20])
        network.run()
        for city, copy in zip(CITIES, group):
            print(f"  {city:7} {copy.show()}")
        berlin.change(remove=[10])
        network.run(until=network.now + 0.1)
        lisbon.change(add=[40])
        network.run()
        print(f"  then the phone removes 10 and the laptop adds 40\n  {'Oslo':7} {oslo.show()}")


# ---- counters


class LastNumber(LastWriter):
    value = 0

    def sell(self):
        self.time, self.value = (self.network.now, self.me), self.value + 1
        self.tell((self.time, self.value))


class PlusOne(Copy):
    value = 0

    def sell(self):
        self.value += 1
        self.tell(1)

    def receive(self, message):
        self.value += message


class OnePerCity(Copy):
    counts = (0, 0, 0)

    def sell(self):
        self.counts = tuple(n + (city == self.me) for city, n in enumerate(self.counts))
        self.tell(self.counts)

    def receive(self, message):
        self.counts = tuple(map(max, self.counts, message))

    @property
    def value(self):
        return sum(self.counts)


def counters():
    print(f"{'after 1,000 sales':28}" + "".join(f"{city:>8}" for city in CITIES))
    ways = (
        (LastNumber, "the last number wins"),
        (PlusOne, "each message says +1"),
        (OnePerCity, "one number per city"),
    )
    for kind, title in ways:
        network = Network(seed=2, twice=0.02)
        group = three(kind, network)
        for sale in range(1000):
            network.run(until=sale)  # one sale per millisecond
            network.dice.choice(group).sell()
        network.run()
        print(f"{title:28}" + "".join(f"{copy.value:8,}" for copy in group))
    print("one number per city in Oslo:", *(f"{city} {n}" for city, n in zip(CITIES, group[2].counts)))


# ---- sessions


def sessions(customers=10_000):
    """Everybody changes something and looks for it after 5 ms and again after 10 ms."""
    print(f"{'':44}{'own change':>12}{'went back':>12}{'waited':>9}")
    print(f"{'':44}{'missing':>12}{'in time':>12}{'':>9}")
    ways = (
        "any server",
        "writes anywhere, reads always from one server",
        "always the same server",
        "any server, with the version",
    )
    for way in ways:
        dice = random.Random(3)
        missing = back = waited = 0
        for _ in range(customers):
            written = dice.randrange(3)
            arrival = [0 if city == written else dice.expovariate(1 / DELAY) for city in range(3)]
            first, second = dice.randrange(3), dice.randrange(3)
            if way == ways[1]:
                second = first
            elif way == ways[2]:
                first = second = written
            elif way == ways[3]:
                late = max(arrival[first] - 5, 0)
                waited += late + max(arrival[second] - 10 - late, 0)
                continue
            missing += arrival[first] > 5
            back += arrival[first] <= 5 and arrival[second] > 10
        print(f"{way:46}{missing / customers:9.1%}{back / customers:12.1%}{waited / customers:6.1f} ms")


if __name__ == "__main__":
    {"baskets": baskets, "counters": counters, "sessions": sessions}[sys.argv[1]]()
