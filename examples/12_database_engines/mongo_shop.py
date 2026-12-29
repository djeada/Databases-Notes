"""Load the big bookshop into MongoDB, with one document for each of the million orders.

python -m mongo_shop        # needs MongoDB at MONGODB_URL; takes about half a minute

The CSV files come from examples/big_shop.py and the documents from
examples/10_nosql_databases/load_shop.py.
"""

import sys
import tempfile
from pathlib import Path

import big_shop

sys.path.append(str(Path(__file__).resolve().parents[1] / "10_nosql_databases"))
import load_shop

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        big_shop.main(folder)
        load_shop.main(folder, "documents")
