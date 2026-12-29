"""A consumer adds up the orders of a Kafka topic and dies again and again. Does the sum come out right?

python -m one_order_once                  # all four ways
python -m one_order_once work_first 7     # one consumer that dies in its eighth batch

The topic holds 5,000 orders in one partition. The consumer takes them in batches of 100, writes them into
a table (SQLite, in the file results.db), and stores how far it is, the offset. In its eighth batch it
dies between these two steps, or halfway through the writing if that comes last. Then the next one starts.
"""

import os
import random
import sqlite3
import subprocess
import sys
import time

from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

BROKER, TOPIC, ORDERS, BATCH, GOOD = os.environ["KAFKA_BROKER"], "paid", 5000, 100, 7
DEATH = 9  # the exit code of a consumer that dies on purpose
WAYS = ("note_first", "work_first", "work_first_with_key", "note_with_work")


def fill_topic():
    admin = AdminClient({"bootstrap.servers": BROKER})
    admin.create_topics([NewTopic(TOPIC, 1)])[TOPIC].result()
    producer, rng, total = Producer({"bootstrap.servers": BROKER}), random.Random(1), 0
    for order in range(1, ORDERS + 1):
        cents = 10 * rng.randint(80, 9000)
        total += cents
        producer.produce(TOPIC, key=str(order), value=str(cents))
    producer.flush()
    return total


def database(way):
    db = sqlite3.connect("results.db", autocommit=True)
    db.execute("PRAGMA synchronous = OFF")
    key = "PRIMARY KEY" if way == "work_first_with_key" else ""
    db.execute(f"CREATE TABLE IF NOT EXISTS {way} (order_id INTEGER {key}, cents INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS progress (way TEXT PRIMARY KEY, next INTEGER)")
    return db


def stored_offset(consumer, place):
    while True:
        try:
            return max(consumer.committed([place])[0].offset, 0)
        except KafkaException:  # a new broker needs a moment until it can answer this
            time.sleep(0.5)


def consume(way, dies_after):
    db = database(way)
    consumer = Consumer({"bootstrap.servers": BROKER, "group.id": way, "enable.auto.commit": False,
                         "auto.offset.reset": "earliest"})  # fmt: skip
    place = TopicPartition(TOPIC, 0)
    if way == "note_with_work":
        row = db.execute("SELECT next FROM progress WHERE way = ?", (way,)).fetchone()
        place.offset = row[0] if row else 0
    else:
        place.offset = stored_offset(consumer, place)
    consumer.assign([place])
    following, batches = place.offset, 0
    while following < ORDERS:
        batch = []
        while len(batch) < BATCH and following < ORDERS:
            message = consumer.poll(1)
            if message and not message.error():
                batch.append((int(message.key()), int(message.value())))
                following = message.offset() + 1
        batches += 1
        dies = batches > dies_after
        if way == "note_first":
            consumer.commit(asynchronous=False)
        db.execute("BEGIN")
        rows = batch[: BATCH // 2] if dies and way == "note_first" else batch
        db.executemany(f"INSERT OR IGNORE INTO {way} VALUES (?, ?)", rows)
        if way == "note_with_work":
            db.execute("INSERT OR REPLACE INTO progress VALUES (?, ?)", (way, following))
            if dies:
                os._exit(DEATH)
        db.execute("COMMIT")
        if dies:
            os._exit(DEATH)
        if way.startswith("work_first"):
            consumer.commit(asynchronous=False)


def main():
    total = fill_topic()
    print(f"{'':<21}deaths   rows written     missing     doubled   error of the sum")
    for way in WAYS:
        deaths = 0
        while code := subprocess.run([sys.executable, "-m", "one_order_once", way, str(GOOD)]).returncode:
            if code != DEATH:
                sys.exit(f"{way} has ended with the code {code}")
            deaths += 1
        rows, different, cents = (
            database(way)
            .execute(f"SELECT count(*), count(DISTINCT order_id), sum(cents) FROM {way}")
            .fetchone()
        )
        error = 100 * (cents - total) / total
        print(
            f"{way:<21}{deaths:6} {rows:14,} {ORDERS - different:11,} {rows - different:11,} {error:+16.1f} %"
        )


if __name__ == "__main__":
    if len(sys.argv) == 3:
        consume(sys.argv[1], int(sys.argv[2]))
    else:
        main()
