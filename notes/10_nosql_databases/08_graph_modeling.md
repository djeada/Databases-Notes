# Graph Modeling

On the page of *SQL Practice* the shop wants to show what else its buyers have bought. To find out, one goes from the book to the orders that contain it, from there to the customers, to all their other orders, and to the books in those. In a relational database each of these steps is a join. One can also look at it differently. The customers, orders and books are points, the connections between them are lines, and the question is a walk along the lines.

A graph database stores the data in exactly this form. It is easy to be won over by the pictures, because everything is somehow connected with everything. So this note asks the shop's questions in Neo4j 2026.11 *and* in PostgreSQL, on the same million orders, and looks at where the graph is really better. How Neo4j stores the lines and how to read its plans is the subject of the [note on Neo4j](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/05_neo4j.md).

## Points and lines

The points are called **nodes**. A node has a label that says what it is, and properties, such as a name. The lines are called **relationships**. Each has one type, a direction, a start and an end, and it can have properties too. The query language **Cypher** draws them with brackets and arrows. Here are Alice's first orders with their books:

<!-- run: neo4j big -->
```sql
MATCH (:Customer {customer_id: 1})-[:PLACED]->(o:Order)-[c:CONTAINS]->(p:Product)
RETURN o.order_date, o.order_id, c.quantity, p.title
ORDER BY o.order_id LIMIT 4;
```
```text
+-----------------------------------------------------------------------------+
| o.order_date | o.order_id | c.quantity | p.title                            |
+-----------------------------------------------------------------------------+
| 2023-07-16   | 122249     | 1          | "Networks Atlas, Second Edition"   |
| 2023-07-21   | 126122     | 1          | "Databases Stories in Depth"       |
| 2023-09-05   | 157515     | 3          | "Gardening Primer"                 |
| 2023-09-05   | 157515     | 1          | "History Notebook, Second Edition" |
+-----------------------------------------------------------------------------+

4 rows
```

`MATCH` describes a pattern, and the answer has one row for each place in the graph where the pattern fits. The quantity is a property of the relationship, because it belongs neither to the order alone nor to the book alone. In the relational shop it is a column of `order_items`, and the whole table `order_items` has turned into relationships.

![Alice has placed orders 101 and 102, Bob has placed order 103. Orders 101 and 102 contain Database Basics, orders 101 and 103 contain SQL Practice, so a path leads from Alice over SQL Practice to Bob](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/08_graph_modeling_shop.svg)

The direction is always stored, and it should be read as a sentence: a customer placed an order. When asking, you may go against the arrow, `<-[:PLACED]-`, or leave the direction open with `-[:PLACED]-`. So one relationship is enough, and there is no need for a second one, `WAS_PLACED_BY`, in the other direction.

## What becomes a node?

Couldn't one save the orders and simply draw `(Alice)-[:BOUGHT]->(SQL Practice)`? For the question of this note that would even be quicker. But a relationship has exactly two ends. An order has a customer, several books, a day, a status and an address. If it is only a line between Alice and a book, nobody can say anymore which books were in the same parcel, and there is nothing to which one could attach the invoice. So anything that connects more than two things, or that other things refer to, becomes a node.

The next question is what stays a property. The price of a book is one, for nobody walks from one book to all others that cost 25 dollars. With the author it is different. If `author: 'Ada Miller'` is a text in each book, then "other books by the same author" is a search through all books. If the author is a node, it is two steps. The test is whether you want to go *through* it to something else.

A `BOUGHT` relationship can still be useful, next to the orders and not instead of them. It is a shortcut that turns two steps into one. But it is a copy, and somebody has to keep it correct when an order is canceled.

Give the relationships types that say something. With `RELATED_TO` everywhere, each query must look at every line and check a property to see what it means. With `PLACED` and `CONTAINS` it only follows the ones it needs.

## One question in two languages

Now to the buyers of *SQL Practice*, book 20. In Cypher the walk looks like this:

```sql
MATCH (:Product {product_id: 20})<-[:CONTAINS]-()<-[:PLACED]-(buyer)
WITH DISTINCT buyer
MATCH (buyer)-[:PLACED]->()-[:CONTAINS]->(also)
WITH DISTINCT buyer, also
RETURN also.title, count(*) AS buyers
ORDER BY buyers DESC LIMIT 4;
```
```text
+---------------------------------------------+
| also.title                         | buyers |
+---------------------------------------------+
| "SQL Practice"                     | 7135   |
| "Statistics Basics for Beginners"  | 6090   |
| "History Notebook, Second Edition" | 5607   |
| "Chess Stories in Depth"           | 5294   |
+---------------------------------------------+

4 rows
```

(The first place goes to the book itself, of course.) `WITH` passes an interim result on, here each buyer once. In SQL the same thing needs four joins:

<!-- run: postgres big -->
```sql
CREATE INDEX ON order_items (product_id);
CREATE INDEX ON orders (customer_id);

WITH buyers AS (
    SELECT DISTINCT customer_id FROM order_items JOIN orders USING (order_id) WHERE product_id = 20
), bought AS (
    SELECT DISTINCT customer_id, product_id
    FROM buyers JOIN orders USING (customer_id) JOIN order_items USING (order_id)
)
SELECT title, count(*) AS buyers FROM bought JOIN products USING (product_id)
GROUP BY product_id, title ORDER BY buyers DESC LIMIT 4;
```
```text
CREATE INDEX
CREATE INDEX
              title               | buyers
----------------------------------+--------
 SQL Practice                     |   7135
 Statistics Basics for Beginners  |   6090
 History Notebook, Second Edition |   5607
 Chess Stories in Depth           |   5294
(4 rows)
```

The numbers agree. The Cypher text is shorter and shows the walk, and whoever draws it on a whiteboard has almost written it down. And the time? The program [`also_bought.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/also_bought.py) asks both databases for a slow seller, for *SQL Practice* and for the bestseller, several times each, with everything in memory:

<!-- run: postgres big varies: number -->
```console
$ python -m also_bought
book  order lines   Neo4j  PostgreSQL
4120          743     296         654
  20        9,287   1,065       1,039
1090      110,495   2,927       1,836
```

(Milliseconds.) For the slow seller Neo4j needed about half the time in each of our runs. For the other two books now one was ahead and now the other. And both are far too slow for a page that is opened a hundred times per second. The reason lies in the shop and not in the databases. It has only 500 books and a million orders, so even a slow seller leads to hundreds of buyers, and they lead to tens of thousands of order lines. That is not a walk along a few lines but a visit to half the graph. For such a question one calculates the answer for all books once per night and stores it. That is a table with at most $500\cdot500=250{,}000$ pairs, and any database can look up five rows in it.

## Paths multiply

The `WITH DISTINCT` in the Cypher query is not decoration. Without it Neo4j finds every *path*, and there are many more paths than answers. How many, we can calculate without walking any of them. Take the question "what have the buyers of Alice's books bought?":

<!-- run: postgres big -->
```sql
WITH lines AS (
    SELECT customer_id, product_id FROM order_items JOIN orders USING (order_id)
), per_customer AS (
    SELECT customer_id, count(*) AS lines FROM lines GROUP BY customer_id
)
SELECT (SELECT count(*) FROM lines WHERE customer_id = 1) AS from_alice,
       count(*) AS to_buyers, sum(per_customer.lines) AS to_their_books
FROM lines AS mine JOIN lines AS theirs USING (product_id)
JOIN per_customer ON per_customer.customer_id = theirs.customer_id
WHERE mine.customer_id = 1;
```
```text
 from_alice | to_buyers | to_their_books
------------+-----------+----------------
         13 |    393933 |      142663171
(1 row)
```

Alice's 13 order lines lead over 393,933 paths to buyers and over 143 million paths to their books. The answer has 500 rows. When we wrote the query as a single pattern and let `count(DISTINCT ...)` sort it out at the end, Neo4j worked for two minutes and then gave up with "memory pool out of memory".

Where does such a number come from? If each node has $d$ relationships of the right kind, then one path becomes $d$ after a step, and after $k$ steps there are

$$
d^k .
$$

Let us check this with something simpler. The shop has no friendships, so [`friends.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/10_nosql_databases/friends.py) invents 250,000 of them at random, on average ten for each of the 50,000 customers, and stores them in both databases:

```console
$ python -m friends load
250,000 friendships, 10 friends per customer on average
$ python -m friends paths
steps     paths  people within these steps
    1         5       5
    2        60      65
    3       554     613
    4     5,654   5,843
    5    56,363  34,451
    6   563,916  49,951
```

Alice has only 5 friends. Each of them has, besides her, 10 more on average, so we expect $5\cdot10^{k-1}$ paths, at six steps 500,000. There are 563,916. (Cypher does not use the same relationship twice in one path, so nobody walks back and forth on the same line.) The people grow in the same way at first. Then they run out. After five steps two thirds of all customers are reached, after six nearly everybody, and the paths go on multiplying although there is nobody new to be found.

This is why a variable length needs an upper limit. `-[:FRIEND]-{1,3}` is a reasonable question, `-[:FRIEND]-+` for all paths is a way to stop a server. And it is why one should tell the database early that only the people count and not the paths.

## Who gets further?

The question "who is at most $k$ steps away from Alice?" is made for a graph. In SQL it needs a [recursive query](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/09_hierarchical_data.md):

```sql
WITH RECURSIVE reached (customer_id, steps) AS (
    SELECT 1, 0
    UNION
    SELECT friend_id, steps + 1 FROM reached JOIN friends USING (customer_id) WHERE steps < 3
)
SELECT count(DISTINCT customer_id) - 1 AS people FROM reached;
```
```text
 people
--------
    613
(1 row)
```

In Cypher it is `MATCH (alice:Customer {customer_id: 1})-[:FRIEND]-{1,3}(other) WHERE other <> alice RETURN count(DISTINCT other)`. Both databases get rid of duplicates after every step, so neither has to walk the half million paths:

<!-- run: postgres big varies: number -->
```console
$ python -m friends race
steps  people   Neo4j  PostgreSQL
    1       5     4.6         0.1
    2      65     4.6         0.2
    3     613     4.0         0.6
    4   5,843     5.7         5.5
    5  34,451    18.0        49.6
    6  49,951    56.1       258.3
```

![Left: the number of paths grows tenfold with each step, while the number of people levels off at 50,000. Right: time for the question who is within so many steps; PostgreSQL is faster up to three steps, Neo4j from five on](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/08_graph_modeling_paths.svg)

Up to three steps PostgreSQL is faster, by far. An index lookup finds the friends of one customer within microseconds, and Neo4j needs a few milliseconds for any question at all, however small. From five steps on, Neo4j wins by a factor of three to five. It goes from node to node, while PostgreSQL searches its index once for each of tens of thousands of people. That is a real advantage, but not the abyss that one sometimes reads about. If your questions have two or three steps, you do not need a graph database for the sake of speed.

Now a different question: how is Alice connected with somebody, by the shortest way?

```console
$ python -m friends shortest
Neo4j, SHORTEST        2.9
SQL from one side     46.6
SQL from both sides    2.6
steps from Alice to the 20 others: 6 5 5 5 6 6 5 6 5 4 5 5 6 5 5 6 6 6 5 6
```

(Milliseconds per question.) The simple SQL query starts at Alice and spreads until it meets the other person. For a distance of $L$ steps that is about $d^L$ paths. Neo4j's `SHORTEST` starts from *both* ends, and the two searches meet in the middle, after $2d^{L/2}$. With $d=10$ and $L=6$ that is 2,000 instead of a million. The third line shows that this has nothing magical about it. If you write the same idea in SQL, PostgreSQL is about as fast. But then you have to have the idea, write twenty lines, and know in advance that three steps from each side are enough. In Cypher you write `SHORTEST 1`, and the database has the idea.

I would call this the real advantage of a graph database. It is good at walks whose length and course you do not know in advance, and they stay readable.

## Nodes that know everybody

The calculation with $d^k$ assumes that all nodes have about the same number of relationships. In the invented circle of friends that is so. In the shop it is not. On average a book is in 3,641 order lines and a customer has 39. With these numbers Alice's 13 lines should give $13\cdot3{,}641\cdot39\approx1.8$ million paths. There are 143 million, 77 times as many.

The averages mislead because a path does not choose its nodes fairly. A book with 100,000 lines is reached by 100,000 paths and passes each of them on to 100,000 others. The number of paths through a node is the *square* of its relationships, and the sum of the squares belongs almost entirely to the few large ones. Alice too has bought the bestsellers, as everybody has.

Such **supernodes** exist in every real graph: the bestseller, the country, the "unknown" author, the status "completed". They also make bad answers. That two people have both bought the bestseller, or both live in Germany, says next to nothing about them. So first ask whether the path should lead through them at all. A country is often better as a property. For recommendations one leaves out the books that everybody has, or gives them less weight. Where the path must go through, limit it, for example to orders of the last three months. And start at the small end: "is the bestseller in order 769903?" looks at four relationships from the order's side and at 110,495 from the book's.

## A graph next to the tables

Orders, stock and payments hardly ever live in a graph database alone. Reports add up everything, which is no walk, and rules like "each order line has a price" are easier to enforce in tables. More often the relational database stays the place where the truth lives, and the graph is a copy that is made from it for certain questions, nightly or [event by event](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/05_streaming_kafka_and_cdc.md). Then plan three things. Each node keeps the key from the original table, so that loading twice does not give two Alices. It must be possible to build the graph anew from scratch. And if Alice wants to be deleted, she must be deleted here as well. In a graph this deserves special care, because it shows who is connected with whom, which is often more delicate than the single facts.

Before that, try the question in the database you already have. A table of pairs and a recursive query are a graph too, and up to three steps they are a fast one. The graph database is worth its extra server when the walks are long or of unknown length, when new kinds of walks are thought up every week, and when they usually start at one node and not everywhere. Who controls this company through which others? Which services fail if this one does? Over which shared cards and addresses does this new account hang together with a blocked one? In these questions the connection *is* the answer.

## Questions

<details>
<summary>1. The shop wants to know the total sales for each month. Is that a question for the graph?</summary>

No. It has to visit every order line, and there is nothing to walk along. In the graph each amount is a property of one of 1.8 million relationships, which are looked at one by one. A relational database reads the table from beginning to end, and a [column store](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/01_data_warehousing.md) only the two columns that matter.

</details>

<details>
<summary>2. In a social network each person has 200 friends on average. How many paths have three steps, and why is the number of people much smaller?</summary>

About $200^3=8$ million if the friendships were random. But friends of a person often know each other. Many of the 200 friends of your friend are already among your own, so different paths lead to the same people. In a random graph this happens only when it is nearly exhausted, in a real one from the second step on. That is why "count each person once" helps even more in reality than in our experiment.

</details>

<details>
<summary>3. Would you model the reviews of books as a relationship, <code>(Alice)-[:REVIEWED {stars: 5, text: '...'}]->(book)</code>, or as nodes?</summary>

As long as a review is only stars and a text of one customer about one book, the relationship is enough, since it has exactly two ends. As soon as others can mark a review as helpful, answer it or report it, something must point at the review, and no relationship can end at another relationship. Then it has to be a node. If you expect this, begin with the node.

</details>

<details>
<summary>4. "Shortest path" from Alice to a customer who has no friends at all: what does it cost from Alice's side, and what from both sides?</summary>

From Alice's side everything. The search spreads over all customers whom she can reach, nearly 50,000, before it knows that there is no path. From both sides it is over at once, because on the other side there is nothing to spread. The search should always continue on the side that has fewer open ends.

</details>
