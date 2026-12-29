"""How much memory of the NameNode does a file cost, however small it is?

python -m small_files 500              # copies a folder with that many files of 1 kB into HDFS, twice

The first copy warms up the NameNode, the second is measured. The memory is what is in use on the heap of
its Java process after a garbage collection.
"""

import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def heap():
    """The signal makes the NameNode collect its garbage and write a list of its objects into its log."""
    log, pid = Path("namenode1.log"), int(Path("namenode.pid").read_text())
    seen = len(log.read_text())
    os.kill(pid, signal.SIGQUIT)
    while not (total := re.search(r"^Total +\d+ +(\d+)", log.read_text()[seen:], re.MULTILINE)):
        time.sleep(0.2)
    return int(total[1])


def main(count):
    with tempfile.TemporaryDirectory(dir=".") as folder:
        for number in range(count):
            Path(folder, f"{number}.csv").write_text("x" * 999 + "\n")
        for name in ("warm", "small"):
            before = heap()
            subprocess.run(["hdfs", "dfs", "-put", "-t", "8", folder, f"/{name}"], check=True)
            grown = heap() - before
    print(f"{count} small files: {grown / 1000:.0f} kB more on the heap, {grown / count:.0f} bytes for each")


if __name__ == "__main__":
    main(int(sys.argv[1]))
