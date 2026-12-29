"""How many passwords can a thief of the stored hashes try per second, and how long does it take?

python -m guess_speed

The speed is measured on one core of this computer. Nothing is guessed here.
"""

import hashlib
import time

ITERATIONS = 4096  # the default of scram_iterations
PASSWORDS = {
    "a word from a list of 10 million": 10_000_000 * 2,  # the last one on the list
    "8 random lower-case letters": 26**8,
    "8 random letters and digits": 62**8,
    "4 random words out of 7,776": 7776**4,
    "20 random letters and digits": 62**20,
}
UNITS = [("years", 365.25 * 86400), ("days", 86400), ("hours", 3600), ("minutes", 60), ("seconds", 1)]


def rate(guesses, work):
    """Guesses per second, the best of three tries."""
    times = []
    for _ in range(3):
        start = time.perf_counter()
        work()
        times.append(time.perf_counter() - start)
    return guesses / min(times)


def rate_md5():
    """A guess is one block of 64 bytes for MD5, so the speed for a long text gives the limit."""
    text = bytes(2**27)
    return rate(len(text) / 64, lambda: hashlib.md5(text).digest())


def rate_scram(guesses=500):
    def work():
        for number in range(guesses):
            hashlib.pbkdf2_hmac("sha256", b"%d" % number, b"salt", ITERATIONS)

    return rate(guesses, work)


def readable(seconds):
    name, size = next((unit for unit in UNITS if seconds >= unit[1]), UNITS[-1])
    value = seconds / size
    return (
        f"{value:.1f} {name}"
        if value < 100
        else f"{value:,.0f} {name}"
        if value < 1e7
        else f"{value:.0e} {name}"
    )


def main():
    md5, scram = rate_md5(), rate_scram()
    print(f"{'':<34}{'md5':>16}{'scram-sha-256':>16}")
    print(f"{'guesses per second':<34}{md5:>16,.0f}{scram:>16,.0f}")
    for name, count in PASSWORDS.items():
        average = count / 2  # on average half of all possibilities have to be tried
        print(f"{name:<34}{readable(average / md5):>16}{readable(average / scram):>16}")


if __name__ == "__main__":
    main()
