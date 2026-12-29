"""Eight clients sell the last 100 copies of a book in Neo4j, with and without a lock.

python -m graph_last_copies        # needs a running Neo4j with a (:Product {product_id: 20})

Each client tries 50 times. A sale is allowed only while the stock is above zero.
"""

import os
from concurrent.futures import ThreadPoolExecutor

import neo4j

COPIES, CLIENTS, TRIES = 100, 8, 50
WAYS = {
    "check, then sell": """
        MATCH (book:Product {product_id: 20}) WHERE book.stock > 0
        SET book.stock = book.stock - 1 RETURN book.stock""",
    "lock, check, sell": """
        MATCH (book:Product {product_id: 20}) SET book.locked = true REMOVE book.locked
        WITH book WHERE book.stock > 0
        SET book.stock = book.stock - 1 RETURN book.stock""",
}


def main():
    driver = neo4j.GraphDatabase.driver(os.environ["NEO4J_URI"])

    def client(sell):
        with driver.session() as session:
            return sum(session.run(sell).single() is not None for _ in range(TRIES))

    for name, sell in WAYS.items():
        driver.execute_query("MATCH (book:Product {product_id: 20}) SET book.stock = $copies", copies=COPIES)
        with ThreadPoolExecutor(CLIENTS) as pool:
            sold = sum(pool.map(client, [sell] * CLIENTS))
        ((stock,),) = driver.execute_query("MATCH (book:Product {product_id: 20}) RETURN book.stock").records
        print(f"{name:<18} {sold} sold, stock {stock}")
    driver.close()


if __name__ == "__main__":
    main()
