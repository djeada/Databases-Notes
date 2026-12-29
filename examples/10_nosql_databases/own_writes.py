"""Bob writes a review and opens the page again. Does he see his review?

python -m own_writes        # 1,000 times each: write to the primary, then read from a secondary

Needs the three servers of replica_set.py.
"""

from pymongo import MongoClient, ReadPreference
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

TIMES = 1000
client = MongoClient("127.0.0.1:27017", replicaSet="shop")


def misses(name, concern, session=None):
    reviews = client.shop.get_collection("reviews", write_concern=WriteConcern(concern))
    if session:
        reviews = reviews.with_options(read_concern=ReadConcern("majority"))
    away = reviews.with_options(read_preference=ReadPreference.SECONDARY)
    reviews.drop()
    count = 0
    for number in range(TIMES):
        reviews.insert_one({"_id": number}, session=session)
        count += away.find_one({"_id": number}, session=session) is None
    print(f"{name:<34}{count:>5} of {TIMES} reviews not found")


misses("w: 1", 1)
misses("w: majority", "majority")
with client.start_session(causal_consistency=True) as session:
    misses("majority in a causal session", "majority", session)
