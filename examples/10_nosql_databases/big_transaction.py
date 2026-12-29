"""Change 100,000 documents in one transaction, on a server with a small cache.

python -m big_transaction      # needs MongoDB at MONGODB_URL
"""

import os

from pymongo import MongoClient
from pymongo.errors import OperationFailure

BOOKS, ATTEMPTS = 100_000, 3
client = MongoClient(os.environ["MONGODB_URL"])
books = client.big_transaction.books
books.drop()
books.create_index("edition")
books.insert_many({"_id": n, "price_cents": 1500, "edition": 1} for n in range(BOOKS))
for attempt in range(1, ATTEMPTS + 1):
    try:
        with client.start_session() as session, session.start_transaction():
            books.update_many({}, {"$inc": {"price_cents": 100}, "$set": {"edition": 2}}, session=session)
    except OperationFailure as error:
        print(f"attempt {attempt}: {error.details['codeName']}, {error.details['errorLabels'][0]}")
print("books with the new price:", books.count_documents({"edition": 2}))
client.drop_database("big_transaction")
