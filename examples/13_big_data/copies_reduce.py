"""The reduce step: the pairs arrive sorted by the book, so each sum is ready when the next book begins."""

import sys
from itertools import groupby

pairs = (line.rstrip().split("\t") for line in sys.stdin)
for product_id, group in groupby(pairs, key=lambda pair: pair[0]):
    print(f"{product_id}\t{sum(int(quantity) for _, quantity in group)}")
