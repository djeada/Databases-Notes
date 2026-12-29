"""Flush sixteen small files in Cassandra and add up what compaction writes afterwards.

python -m compaction_steps        # needs a running Cassandra, cqlsh and nodetool

Every file has 5,000 new rows. Four files of about the same size are merged into one.
"""

import json
import subprocess
import time

FILES, ROWS = 16, 5_000
TABLE = """CREATE TABLE visits (visit_id int PRIMARY KEY, page text)
    WITH compression = {'enabled': false} AND compaction =
    {'class': 'SizeTieredCompactionStrategy', 'min_threshold': 4, 'min_sstable_size': 0};"""


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def sizes():
    """Sizes of the data files in MB, the largest first."""
    listing = run("bash", "-c", "stat -c %s $CASSANDRA_DATA/shop/visits-*/*-Data.db 2> /dev/null || true")
    return sorted((int(size) / 1e6 for size in listing.split()), reverse=True)


def after_compaction(number):
    """The sizes, as soon as all compactions are done that follow from this flush."""
    expected = sum(int(digit) for digit in f"{number // 16}{number // 4 % 4}{number % 4}")
    while len(found := sizes()) != expected:
        time.sleep(0.05)
    return found


def main():
    shell = subprocess.Popen(
        ["cqlsh", "-k", "shop"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1
    )
    print(TABLE, file=shell.stdin)
    print("flush  files afterwards (MB)")
    flushed = 0
    for number in range(1, FILES + 1):
        with open("visits.csv", "w") as file:
            for visit in range(ROWS * number - ROWS, ROWS * number):
                print(f"{visit},page {visit % 97:03} of the catalogue {'x' * 60}", file=file)
        print("COPY visits (visit_id, page) FROM 'visits.csv' WITH NUMPROCESSES = 1;", file=shell.stdin)
        while "rows imported" not in shell.stdout.readline():
            pass
        run("nodetool", "flush", "shop", "visits")
        found = after_compaction(number)
        print(f"{number:>5}  {' '.join(f'{size:.1f}' for size in found)}")
        flushed = flushed or FILES * found[0]
    history = json.loads(run("nodetool", "compactionhistory", "-F", "json"))["CompactionHistory"]
    merged = sum(int(entry["bytes_out"]) for entry in history if entry["columnfamily_name"] == "visits")
    print(f"written by flushes: {flushed:.1f} MB, by compaction: {merged / 1e6:.1f} MB")
    shell.stdin.close()
    shell.wait()


if __name__ == "__main__":
    main()
