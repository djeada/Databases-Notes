"""The map step: one order line in, one pair of book and copies out."""

import sys

for line in sys.stdin:
    order_id, line_number, product_id, quantity, price = line.rstrip().split(",")
    if product_id != "product_id":  # the first line of the file
        print(f"{product_id}\t{quantity}")
