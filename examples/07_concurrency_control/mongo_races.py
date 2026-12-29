"""Five races in MongoDB, each with a careless and a careful version.

python -m mongo_races        # needs a replica set (one server is enough) at MONGODB_URL

Every result is checked, so the program stops with an error if a race does not end as described.
"""

import concurrent.futures as cf
import os
import threading

from pymongo import MongoClient, UpdateOne
from pymongo.errors import DuplicateKeyError, OperationFailure

client = MongoClient(os.environ.get("MONGODB_URL", "mongodb://127.0.0.1:27017/?replicaSet=shop"))
db = client.races
COPY = {"_id": 20, "stock": 5, "version": 0}


def report(race, careless, careful):
    print(f"{race:<22}{careless:<38}{careful}")


def lost_update():
    """Two sales of a book of which 5 copies are left. The careless version writes a calculated number."""
    db.products.replace_one({"_id": 20}, COPY, upsert=True)
    alice, bob = db.products.find_one({"_id": 20}), db.products.find_one({"_id": 20})
    for seen in (alice, bob):
        db.products.update_one({"_id": 20}, {"$set": {"stock": seen["stock"] - 1}})
    careless = db.products.find_one({"_id": 20})["stock"]

    db.products.replace_one({"_id": 20}, COPY)
    for _ in ("Alice", "Bob"):
        db.products.update_one({"_id": 20, "stock": {"$gte": 1}}, {"$inc": {"stock": -1}})
    careful = db.products.find_one({"_id": 20})["stock"]
    assert (careless, careful) == (4, 3)
    report("two sales from 5", f"stock {careless}", f"stock {careful} with $inc")


def stale_version():
    """The same with a version number in the condition: the second writer finds nothing to change."""
    db.products.replace_one({"_id": 20}, COPY)
    alice, bob = db.products.find_one({"_id": 20}), db.products.find_one({"_id": 20})
    matched = [
        db.products.update_one(
            {"_id": 20, "version": seen["version"]},
            {"$set": {"stock": seen["stock"] - 1}, "$inc": {"version": 1}},
        ).matched_count
        for seen in (alice, bob)
    ]
    assert matched == [1, 0]
    report("", "", f"matched {matched[0]} and {matched[1]} with a version")


def one_room():
    """Two bookings of the reading room for the same evening."""
    evening = {"room": 1, "evening": "2026-03-14", "status": "confirmed"}
    db.bookings.drop()
    free = [db.bookings.find_one(evening) is None for _ in ("Alice", "Bob")]
    db.bookings.insert_many([evening | {"customer": n} for n, ok in enumerate(free, 1) if ok])
    careless = db.bookings.count_documents(evening)

    db.bookings.drop()
    db.bookings.create_index(
        [("room", 1), ("evening", 1)], unique=True, partialFilterExpression={"status": "confirmed"}
    )
    db.bookings.insert_one(evening | {"customer": 3, "status": "cancelled"})  # does not count
    refused = 0
    for customer in (1, 2):
        try:
            db.bookings.insert_one(evening | {"customer": customer})
        except DuplicateKeyError:
            refused += 1
    careful = db.bookings.count_documents(evening)
    assert (careless, careful, refused) == (2, 1, 1)
    report("one evening", f"{careless} bookings", f"{careful} booking, 1 refused by a unique index")


def upserts():
    """Eight connections count visits with "update or insert", 300 different pages one after the other."""

    def visit(page):
        start.wait()
        try:
            visits.update_one({"page": page}, {"$inc": {"visits": 1}}, upsert=True)
        except DuplicateKeyError:  # somebody else has just inserted it
            visits.update_one({"page": page}, {"$inc": {"visits": 1}})

    extra = []
    with cf.ThreadPoolExecutor(8) as pool:
        for unique in (False, True):
            visits = db.visits
            visits.drop()
            visits.create_index("page", unique=unique)
            start = threading.Barrier(8)
            for page in range(300):
                list(pool.map(visit, [page] * 8))
            extra.append(visits.count_documents({}) - 300)
    assert extra[0] > 0 and extra[1] == 0
    report("300 upserts, 8 times", f"{extra[0]} documents too many", "0 too many with a unique index")


def two_documents():
    """A copy moves from the storeroom to the shelf, and the program fails in the middle."""

    def move(session=None):
        db.places.update_one({"_id": "storeroom"}, {"$inc": {"copies": -1}}, session=session)
        raise RuntimeError("the power is gone")

    totals = []
    for careful in (False, True):
        db.places.bulk_write(
            [UpdateOne({"_id": p}, {"$set": {"copies": 5}}, upsert=True) for p in ("storeroom", "shelf")]
        )
        try:
            if careful:
                with client.start_session() as session:
                    session.with_transaction(move)
            else:
                move()
        except RuntimeError:
            totals.append(sum(place["copies"] for place in db.places.find()))
    assert totals == [9, 10]
    report("failure in a move", f"{totals[0]} of 10 copies left", f"{totals[1]} of 10 with a transaction")


def write_conflict():
    """Two transactions change one document. The later one is refused at once and starts again."""
    db.products.replace_one({"_id": 20}, COPY)
    labels, attempts = [], []

    def sell(session):
        attempts.append(db.products.find_one({"_id": 20}, session=session)["stock"])
        if len(attempts) == 1:
            db.products.update_one({"_id": 20}, {"$inc": {"stock": -1}})  # Bob is faster
        try:
            db.products.update_one({"_id": 20}, {"$inc": {"stock": -1}}, session=session)
        except OperationFailure as error:
            labels.extend(error.details["errorLabels"])
            raise

    with client.start_session() as session:
        session.with_transaction(sell)
    assert attempts == [5, 4] and labels == ["TransientTransactionError"]
    report("write conflict", labels[0], f"attempt 2 reads {attempts[1]}, not {attempts[0]}, and succeeds")


if __name__ == "__main__":
    report("race", "careless", "careful")
    for race in (lost_update, stale_version, one_room, upserts, two_documents, write_conflict):
        race()
    client.drop_database("races")
