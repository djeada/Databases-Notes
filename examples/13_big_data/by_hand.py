"""Map and reduce with a few processes and files: how many different customers has each book?

python -m by_hand big_shop 4           # four reducers and what each of them has to do
python -m by_hand big_shop scale       # 4 to 64 reducers, compared with Amdahl's law

The map tasks read one piece of the file sales.csv each (book, customer) and write every line into one of
as many files as there are reducers, chosen by a hash of the book. A reduce task reads its files from all
map tasks and collects the customers of each book. Four processes do the work. The time of a task is its
own processor time, so it does not matter how many of them run at once or what else the computer does.
"""

import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
from zlib import crc32

import duckdb

PIECES, PROCESSES, SALES, OUT = 8, 4, Path("sales.csv"), Path("shuffle")


def prepare(shop):
    if not SALES.exists():
        duckdb.sql(f"""COPY (SELECT product_id, customer_id FROM '{shop}/order_items.csv'
                       JOIN '{shop}/orders.csv' USING (order_id) ORDER BY order_id, line_number)
                       TO '{SALES}' (HEADER false)""")
    OUT.mkdir(exist_ok=True)


def map_task(piece, reducers, divided):
    """A line belongs to the piece in which it begins, so the first, half line is left to the neighbor."""
    size = SALES.stat().st_size
    start, end = size * piece // PIECES, size * (piece + 1) // PIECES
    lines = [[] for _ in range(reducers)]
    with open(SALES, "rb") as file:
        if start:
            file.seek(start - 1)
            file.readline()
        while file.tell() < end and (line := file.readline()):
            book, _, customer = line.partition(b",")
            key = book + customer if book in divided else book
            lines[crc32(key) % reducers].append(line)
    for reducer, part in enumerate(lines):
        (OUT / f"{piece}-{reducer}").write_bytes(b"".join(part))


def reduce_task(reducer):
    began = time.process_time()
    customers, count = defaultdict(set), 0
    for piece in range(PIECES):
        with open(OUT / f"{piece}-{reducer}", "rb") as file:
            for line in file:
                book, _, customer = line.partition(b",")
                customers[book].add(int(customer))
                count += 1
    result = {book: len(group) for book, group in customers.items()}
    return count, time.process_time() - began, result


def job(pool, reducers, divided=()):
    pool.starmap(map_task, [(piece, reducers, divided) for piece in range(PIECES)])
    work = pool.map(reduce_task, range(reducers), chunksize=1)
    total = defaultdict(int)
    for _, _, result in work:
        for book, customers in result.items():
            total[book] += customers  # a divided book has a part in several reducers
    return [count for count, _, _ in work], [seconds for _, seconds, _ in work], dict(total)


def main(shop, reducers):
    prepare(shop)
    with Pool(PROCESSES) as pool:
        if reducers != "scale":
            counts, seconds, _ = job(pool, int(reducers))
            print("reducer      lines   seconds")
            for number, row in enumerate(zip(counts, seconds)):
                print(f"{number:7} {row[0]:10,} {row[1]:9.2f}")
            return
        with open(SALES, "rb") as file:
            sold = Counter(line.partition(b",")[0] for line in file)
        books, lines = [book for book, _ in sold.most_common()], sold.total()
        share = sold[books[0]] / lines
        _, _, truth = job(pool, 1)
        print(f"{100 * share:.1f}% of the {lines:,} lines belong to book {books[0].decode()}")
        print("             speed-up   counted   measured   with the first divided")
        print("reducers     (Amdahl)  in lines    in time      1 book   10 books")
        for number in (4, 8, 16, 32, 64):
            law = 1 / (share + (1 - share) / number)
            counts, seconds, _ = job(pool, number)
            print(
                f"{number:8} {law:12.1f} {lines / max(counts):9.1f} {sum(seconds) / max(seconds):10.1f}",
                end="",
            )
            for first in (1, 10):
                counts, _, result = job(pool, number, set(books[:first]))
                assert result == truth
                print(f"{lines / max(counts):{13 if first == 1 else 10}.1f}", end="")
            print()


if __name__ == "__main__":
    main(*sys.argv[1:])
