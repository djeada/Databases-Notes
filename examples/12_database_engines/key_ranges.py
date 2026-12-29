"""Into which ranges do new orders fall? The same 400 orders with three kinds of keys.

    python -m key_ranges

The table has 8 ranges, as if it had grown to 4 GB. The program asks the server for each new key
in which of them it would be stored.
"""

import hashlib

from cluster import cluster

RANGES, OLD, NEW = 8, 1_000_000, 400
STEP = OLD // RANGES
BIG = 2**63


def scattered(number):
    """A number that looks random but always belongs to the same order."""
    return int.from_bytes(hashlib.sha256(str(number).encode()).digest()[:8]) % BIG


def main():
    kinds = {
        "counted up": (STEP, lambda number: number),
        "scattered": (BIG // RANGES, scattered),
    }
    with cluster(1) as connect:
        session = connect()
        print("new orders per range")
        for name, (step, key) in kinds.items():
            table = name.replace(" ", "_")
            session.execute(f"CREATE TABLE {table} (order_id INT PRIMARY KEY)")
            borders = ", ".join(f"({step * number})" for number in range(1, RANGES))
            session.execute(f"ALTER TABLE {table} SPLIT AT VALUES {borders}")
            rows = session.execute(
                f"SELECT range_id FROM [SHOW RANGES FROM TABLE {table}] ORDER BY start_key"
            )
            counts = dict.fromkeys((row[0] for row in rows), 0)
            for number in range(OLD, OLD + NEW):
                place = session.execute(f"SHOW RANGE FROM TABLE {table} FOR ROW ({key(number)})")
                names = [column.name for column in place.description]
                counts[place.fetchone()[names.index("range_id")]] += 1
            print(f"{name:<12}", *(f"{count:5}" for count in counts.values()))


if __name__ == "__main__":
    main()
