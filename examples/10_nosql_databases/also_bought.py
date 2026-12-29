"""Ask Neo4j and PostgreSQL what the buyers of a book have bought besides it, for three books.

python -m also_bought        # needs both servers, each with the big shop

The times are medians in milliseconds.
"""

from friends import connect, median_ms

BOOKS = (4120, 20, 1090)  # a slow seller, SQL Practice, and the bestseller
CYPHER = """
    MATCH (:Product {product_id: $book})<-[:CONTAINS]-()<-[:PLACED]-(buyer)
    WITH DISTINCT buyer
    MATCH (buyer)-[:PLACED]->()-[:CONTAINS]->(also)
    WITH DISTINCT buyer, also
    RETURN also.product_id AS product_id, count(*) AS buyers
    ORDER BY buyers DESC, product_id LIMIT 6"""
SQL = """
    WITH buyers AS (
        SELECT DISTINCT customer_id FROM order_items JOIN orders USING (order_id) WHERE product_id = %(book)s
    ), bought AS (
        SELECT DISTINCT customer_id, product_id
        FROM buyers JOIN orders USING (customer_id) JOIN order_items USING (order_id)
    )
    SELECT product_id, count(*) AS buyers FROM bought
    GROUP BY product_id ORDER BY buyers DESC, product_id LIMIT 6"""


def main():
    graph, tables = connect()

    def ask_graph(book):
        return [tuple(row) for row in graph.run(CYPHER, book=book)]

    def ask_tables(book):
        return tables.execute(SQL, {"book": book}).fetchall()

    print("book  order lines   Neo4j  PostgreSQL")
    for book in BOOKS:
        (lines,) = tables.execute("SELECT count(*) FROM order_items WHERE product_id = %s", [book]).fetchone()
        first, one = median_ms(ask_graph, book)
        second, other = median_ms(ask_tables, book)
        assert first == second, (first, second)
        print(f"{book:>4}  {lines:>11,}  {one:>6,.0f}  {other:>10,.0f}")


if __name__ == "__main__":
    main()
