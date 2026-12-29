"""An invented circle of friends for the 50,000 customers, in Neo4j and in PostgreSQL.

python -m friends load       # 250,000 friendships at random: ten friends per customer on average
python -m friends paths      # how many paths start at Alice, and how many people they reach
python -m friends race       # who is at most so many steps away, asked in both databases
python -m friends shortest   # how far 20 other customers are from Alice

Both servers have to run, Neo4j with nodes (:Customer {customer_id}). The times are in milliseconds.
"""

import os
import random
import statistics
import sys
import time

import neo4j
import psycopg

PEOPLE, PAIRS = 50_000, 250_000
REACH = "MATCH (alice:Customer {customer_id: 1})-[:FRIEND]-{1,%s}(other) WHERE other <> alice "
REACH_SQL = """
    WITH RECURSIVE reached (customer_id, steps) AS (
        SELECT 1, 0
        UNION
        SELECT friend_id, steps + 1 FROM reached JOIN friends USING (customer_id) WHERE steps < %s
    )
    SELECT count(DISTINCT customer_id) - 1 FROM reached"""
SHORTEST = """
    MATCH p = SHORTEST 1 (:Customer {customer_id: 1})-[:FRIEND]-+(:Customer {customer_id: $other})
    RETURN length(p)"""
ONE_SIDE_SQL = """
    WITH RECURSIVE reached (customer_id, steps) AS (
        SELECT 1, 0
        UNION
        SELECT friend_id, steps + 1 FROM reached JOIN friends USING (customer_id)
    )
    SELECT steps FROM reached WHERE customer_id = %s LIMIT 1"""
TWO_SIDES_SQL = """
    WITH RECURSIVE reached (side, customer_id, steps) AS (
        VALUES (1, 1, 0), (2, %s, 0)
        UNION
        SELECT side, friend_id, steps + 1 FROM reached JOIN friends USING (customer_id) WHERE steps < 3
    ), nearest AS (
        SELECT customer_id, side, min(steps) AS steps FROM reached GROUP BY customer_id, side
    ), meetings AS (
        SELECT sum(steps) AS steps FROM nearest GROUP BY customer_id HAVING count(*) = 2
    )
    SELECT min(steps)::int FROM meetings"""


def connect():
    graph = neo4j.GraphDatabase.driver(os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7687")).session()
    tables = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    tables.execute("SET work_mem = '64MB'")
    return graph, tables


def median_ms(ask, *arguments):
    """Ask 200 times or for 4 seconds. Only the second half counts, because Java warms up."""
    times, end = [], time.monotonic() + 4
    while len(times) < 6 or (len(times) < 200 and time.monotonic() < end):
        start = time.perf_counter()
        answer = ask(*arguments)
        times.append(1000 * (time.perf_counter() - start))
    return answer, statistics.median(times[len(times) // 2 :])


def load(graph, tables):
    dice, pairs = random.Random(1), set()
    while len(pairs) < PAIRS:
        one, other = dice.randint(1, PEOPLE), dice.randint(1, PEOPLE)
        if one != other:
            pairs.add((min(one, other), max(one, other)))
    pairs = sorted(pairs)
    tables.execute(
        "CREATE TABLE friends (customer_id int, friend_id int, PRIMARY KEY (customer_id, friend_id))"
    )
    with tables.cursor().copy("COPY friends FROM STDIN") as copy:
        for one, other in pairs:
            copy.write_row((one, other))
            copy.write_row((other, one))
    tables.execute("VACUUM ANALYZE friends")
    for start in range(0, PAIRS, 10_000):
        graph.run(
            """UNWIND $pairs AS pair
            MATCH (one:Customer {customer_id: pair[0]}), (other:Customer {customer_id: pair[1]})
            CREATE (one)-[:FRIEND]->(other)""",
            pairs=[list(pair) for pair in pairs[start : start + 10_000]],
        ).consume()
    print(f"{PAIRS:,} friendships, {2 * PAIRS / PEOPLE:.0f} friends per customer on average")


def paths(graph, _):
    print("steps     paths  people within these steps")
    for steps in range(1, 7):
        exactly = f"MATCH (:Customer {{customer_id: 1}})-[:FRIEND]-{{{steps}}}() RETURN count(*)"
        (number,) = graph.run(exactly).single()
        (people,) = graph.run(REACH % steps + "RETURN count(DISTINCT other)").single()
        print(f"{steps:>5}  {number:>8,}  {people:>6,}")


def race(graph, tables):
    def ask_graph(steps):
        return graph.run(REACH % steps + "RETURN count(DISTINCT other)").single()[0]

    def ask_tables(steps):
        return tables.execute(REACH_SQL, [steps]).fetchone()[0]

    print("steps  people   Neo4j  PostgreSQL")
    for steps in range(1, 7):
        people, one = median_ms(ask_graph, steps)
        found, other = median_ms(ask_tables, steps)
        assert people == found, (people, found)
        print(f"{steps:>5}  {people:>6,}  {one:>6.1f}  {other:>10.1f}")


def shortest(graph, tables):
    others = random.Random(2).sample(range(2, PEOPLE + 1), 20)
    ways = {
        "Neo4j, SHORTEST": lambda: [graph.run(SHORTEST, other=other).single()[0] for other in others],
        "SQL from one side": lambda: [
            tables.execute(ONE_SIDE_SQL, [other]).fetchone()[0] for other in others
        ],
        "SQL from both sides": lambda: [
            tables.execute(TWO_SIDES_SQL, [other]).fetchone()[0] for other in others
        ],
    }
    answers = set()
    for name, ask in ways.items():
        lengths, taken = median_ms(ask)
        answers.add(tuple(lengths))
        print(f"{name:<20}{taken / len(others):>6.1f}")
    (lengths,) = answers  # all three agree
    print("steps from Alice to the 20 others:", *lengths)


if __name__ == "__main__":
    globals()[sys.argv[1]](*connect())
