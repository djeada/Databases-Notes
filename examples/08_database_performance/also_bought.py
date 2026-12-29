"""The answer that is worth caching: which books are most often bought together with this one?

Used by stampede.py and by the Python blocks of the note on caching.
"""

import json
import os

import psycopg
import redis

BESTSELLER = 1090
QUERY = """
    SELECT p.title, count(*) AS together
    FROM order_items AS a
    JOIN order_items AS b USING (order_id)
    JOIN products AS p ON p.product_id = b.product_id
    WHERE a.product_id = %(book)s AND b.product_id <> %(book)s
    GROUP BY p.product_id ORDER BY together DESC, p.product_id LIMIT 5"""


def database():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")  # one query, one processor
    db.prepare_threshold = 0  # plan the statement once for each connection
    return db


def redis_cache():
    return redis.Redis.from_url(os.environ.get("REDIS_URL", "redis://127.0.0.1:6379"), decode_responses=True)


def ask_the_database(db, book):
    """The five titles as JSON text, ready for the cache."""
    return json.dumps([title for title, _ in db.execute(QUERY, {"book": book})])
