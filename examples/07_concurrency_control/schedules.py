"""List every order in which the steps of two transactions can be mixed, and test each one.

python -m schedules          # needs only Python

A step is (r or w, item). A mix is correct if all of its conflicts point the same way. A locking rule
permits a mix if every step gets its lock without waiting. Locks are requested when they are needed.
"""

from itertools import combinations

MOVE = [("r", "storeroom"), ("w", "storeroom"), ("r", "shelf"), ("w", "shelf")]
MOVE_BACK = [("r", "shelf"), ("w", "shelf"), ("r", "storeroom"), ("w", "storeroom")]
COUNT = [("r", "storeroom"), ("r", "shelf")]
PAIRS = {"move, count": (MOVE, COUNT), "move, move": (MOVE, MOVE), "move, move back": (MOVE, MOVE_BACK)}


def mixes(first, second):
    """All ways to mix two lists of steps, as lists of (transaction, operation, item)."""
    length = len(first) + len(second)
    for places in combinations(range(length), len(first)):
        steps = [iter(first), iter(second)]
        order = [0 if place in places else 1 for place in range(length)]
        yield [(who, *next(steps[who])) for who in order]


def correct(mix):
    """True if one transaction comes first in every conflict, as if it had run alone before the other."""
    came_first = {
        early[0]
        for place, early in enumerate(mix)
        for late in mix[place + 1 :]
        if early[0] != late[0] and early[2] == late[2] and "w" in (early[1], late[1])
    }
    return len(came_first) < 2


def permitted(mix, two_phases):
    """True if nobody waits. Without two phases every lock is given back after its step."""
    held = [{}, {}]
    for place, (who, operation, item) in enumerate(mix):
        other = held[1 - who].get(item)
        if other == "w" or (other == "r" and operation == "w"):
            return False
        if held[who].get(item) != "w":
            held[who][item] = operation
        # In both kinds of transaction the last step needs a new lock, so nothing can go back earlier.
        last = all(later[0] != who for later in mix[place + 1 :])
        if last or not two_phases:
            held[who].clear()
    return True


def main():
    print(f"{'':<17}{'mixes':>6}{'correct':>9}{'permitted: a lock per step':>29}{'two phases':>13}")
    for name, pair in PAIRS.items():
        every = list(mixes(*pair))
        allowed = [[mix for mix in every if permitted(mix, rule)] for rule in (False, True)]
        assert all(map(correct, allowed[1])), "the proof is wrong"
        print(
            f"{name:<17}{len(every):>6}{sum(map(correct, every)):>9}{len(allowed[0]):>29}{len(allowed[1]):>13}"
        )


if __name__ == "__main__":
    main()
