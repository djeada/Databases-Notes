"""A tiny database with two pages, a log, and every crash that can happen to it.

python -m toy_log

A purchase changes two pages: the stock goes from 5 to 4 and the sold copies from 3 to 4. Writes
go to the memory of the operating system first. They are certain to be on the disk only after a
sync. If the machine crashes before that, any part of them may have arrived, in any order.
"""

import itertools

OLD, NEW = {"stock": 5, "sold": 3, "log": ()}, {"stock": 4, "sold": 4}
WHOLE_LOG = (("stock", 4), ("sold", 4), "commit")
SYNC, CONFIRM = "sync", "confirm"

METHODS = {
    "no log": [("stock", 4), ("sold", 4), SYNC, CONFIRM],
    "log, but no wait": [("log", WHOLE_LOG), ("stock", 4), ("sold", 4), SYNC, CONFIRM],
    "log first": [("log", WHOLE_LOG), SYNC, CONFIRM, ("stock", 4), ("sold", 4), SYNC],
    "confirm too early": [("log", WHOLE_LOG), CONFIRM, SYNC, ("stock", 4), ("sold", 4), SYNC],
}


def crashes(steps, disk):
    """Every disk that a crash can leave behind, and whether the purchase was confirmed by then."""
    disk, waiting, confirmed = dict(disk), [], False
    for step in [*steps, None]:
        for number in range(len(waiting) + 1):
            for arrived in itertools.combinations(waiting, number):
                yield {**disk, **dict(arrived)}, confirmed
        if step == SYNC:
            disk.update(waiting)
            waiting = []
        elif step == CONFIRM:
            confirmed = True
        elif step:
            waiting.append(step)


def recovery(disk):
    """The writes that repair the disk: everything in the log, if it ends with a commit."""
    return [*disk["log"][:-1], SYNC] if disk["log"][-1:] == ("commit",) else []


def verdict(disk, confirmed):
    pages = {name: disk[name] for name in ("stock", "sold")}
    if pages == NEW:
        return "purchase kept"
    if pages == {"stock": 5, "sold": 3}:
        return "confirmed, but lost" if confirmed else "never happened"
    return "half a purchase"


def main():
    verdicts = ["never happened", "purchase kept", "half a purchase", "confirmed, but lost"]
    print(f"{'':<20}{'crashes':>8}" + "".join(f"{name:>{len(name) + 3}}" for name in verdicts))
    for name, steps in METHODS.items():
        count = dict.fromkeys(verdicts, 0)
        for disk, confirmed in crashes(steps, OLD):
            # the recovery can crash as well, and then it starts again from the beginning
            for again, _ in crashes(recovery(disk), disk):
                *_, (final, _) = crashes(recovery(again), again)
                count[verdict(final, confirmed)] += 1
        print(f"{name:<20}{sum(count.values()):>8}" + "".join(f"{count[v]:>{len(v) + 3}}" for v in verdicts))


if __name__ == "__main__":
    main()
