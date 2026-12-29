"""A counter with one clerk: how long is one there, if customers come at random moments?

python -m one_counter

S is the mean time of service. Three kinds of shops: service times that vary at random
(exponentially distributed), service times that are always the same, and four clerks with one line.
"""

import heapq

import numpy as np

CUSTOMERS = 400_000
SHOPS = {
    "one clerk, times vary": (1, True),
    "one clerk, always the same": (1, False),
    "four clerks": (4, True),
}


def time_in_shop(load, clerks, vary, rng):
    arrival = np.cumsum(rng.exponential(1 / (load * clerks), CUSTOMERS))
    service = rng.exponential(1, CUSTOMERS) if vary else np.ones(CUSTOMERS)
    free, total = [0.0] * clerks, 0.0
    for came, needs in zip(arrival.tolist(), service.tolist()):
        done = max(came, heapq.heappop(free)) + needs
        heapq.heappush(free, done)
        total += done - came
    return total / CUSTOMERS


def main():
    loads = (0.3, 0.5, 0.7, 0.8, 0.9, 0.95)
    print(f"{'busy':<28}" + "".join(f"{100 * load:6.0f}%" for load in loads))
    print(f"{'1 / (1 - U)':<28}" + "".join(f"{1 / (1 - load):7.1f}" for load in loads))
    for name, (clerks, vary) in SHOPS.items():
        rng = np.random.default_rng(1)
        times = [time_in_shop(load, clerks, vary, rng) for load in loads]
        print(f"{name:<28}" + "".join(f"{value:7.1f}" for value in times))


if __name__ == "__main__":
    main()
