"""Where are the blocks of a file in HDFS? A short form of the report of "hdfs fsck".

python -m blocks /shop/order_items.csv
"""

import re
import subprocess
import sys

report = subprocess.run(
    ["hdfs", "fsck", sys.argv[1], "-files", "-blocks", "-locations"], capture_output=True, text=True
).stdout
print("block      bytes   on the DataNodes")
for number, size, places in re.findall(
    r"^(\d+)\. \S+ len=(\d+) Live_repl=\d+ +\[(.*)\]$", report, re.MULTILINE
):
    # DataNode 2 of tools/engine_hdfs.py listens on port 9821
    nodes = sorted(re.findall(r":98(\d)1,", places))
    print(f"{number:>5} {int(size):10,}   {' '.join(nodes)}")
