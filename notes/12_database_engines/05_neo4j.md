# Neo4j

Which books are in Alice's orders? PostgreSQL answers by searching: it looks for customer 1 in one index, and then for each order number it finds in another, which has 1.8 million entries. Each search is quick, a few steps from the root of a tree to a leaf. But why search at all? An order never changes its books. The place where they are stored could be written down in the order itself, and then one would only have to go there.

This is the idea behind Neo4j, the best-known graph database. Data is stored as **nodes** and as **relationships** between them, and every node leads directly to its relationships. This note looks at what that saves and what it costs, with the Community Edition 2026.11 and the million orders of the large example shop. How to turn a shop into nodes and relationships, and for which questions this is worth it, is told in [graph modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md).

## Every node knows its neighbors

The language of Neo4j is called Cypher. A pattern in it looks like what it means: a customer in parentheses, an arrow, an order, an arrow, a book. If you put `PROFILE` in front, you get the plan along with the answer:

<!-- run: neo4j big -->
```sql
PROFILE MATCH (:Customer {customer_id: 1})-[:PLACED]->()-[:CONTAINS]->(book)
RETURN count(book.title) AS books;
```
```text
+-------+
| books |
+-------+
| 13    |
+-------+

+----------------------+----+--------------------------------------------------------------------+----------------+------+---------+
| Operator             | Id | Details                                                            | Estimated Rows | Rows | DB Hits |
+----------------------+----+--------------------------------------------------------------------+----------------+------+---------+
| +ProduceResults      |  0 | books                                                              |              1 |    1 |       0 |
| +EagerAggregation    |  1 | count(book.title) AS books                                         |              1 |    1 |      13 |
| +Expand(All)         |  2 | (anon_2)-[:CONTAINS]->(book)                                       |             35 |   13 |      20 |
| +Expand(All)         |  3 | (anon_0)-[:PLACED]->(anon_2)                                       |             20 |    7 |       8 |
| +NodeUniqueIndexSeek |  4 | UNIQUE anon_0:Customer(customer_id) WHERE customer_id = $autoint_0 |              1 |    1 |       2 |
+----------------------+----+--------------------------------------------------------------------+----------------+------+---------+

Total database accesses: 43

1 row
```

(The columns for memory and the page cache are left out here.) Read it from the bottom up. The number of the customer is looked up in an index, because the start has to be found somehow. From then on nothing is searched. `Expand` goes from a node along its relationships. A **db hit** is one access to the storage, and the numbers can be predicted: one for each node that is left, and one for each relationship that is followed. One customer with 7 orders makes $1+7=8$. Seven orders with 13 lines make $7+13=20$. Then the titles of 13 books are read.

![In PostgreSQL the way from an order to its lines leads through three levels of an index to a page of the table. In Neo4j the order leads directly to its relationships and over them to the books](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/05_neo4j_walk.svg)

Nothing in this calculation depends on the size of the shop. If it had a hundred times as many customers, these steps would still cost 8, 20 and 13. This is called **index-free adjacency**. Here is the same question in PostgreSQL, with an index on the customer of an order:

<!-- run: postgres big varies: /(hit|read)=\d+/ -->
```sql
CREATE INDEX ON orders (customer_id);
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(title) FROM orders JOIN order_items USING (order_id) JOIN products USING (product_id)
WHERE customer_id = 1;
```
```text
CREATE INDEX
                                           QUERY PLAN
------------------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=61 read=16
   ->  Nested Loop (actual rows=13.00 loops=1)
         Buffers: shared hit=61 read=16
         ->  Nested Loop (actual rows=13.00 loops=1)
               Buffers: shared hit=22 read=16
               ->  Bitmap Heap Scan on orders (actual rows=7.00 loops=1)
                     Recheck Cond: (customer_id = 1)
                     Heap Blocks: exact=7
                     Buffers: shared hit=1 read=9
                     ->  Bitmap Index Scan on orders_customer_id_idx (actual rows=7.00 loops=1)
                           Index Cond: (customer_id = 1)
                           Index Searches: 1
                           Buffers: shared read=3
               ->  Index Scan using order_items_pkey on order_items (actual rows=1.86 loops=7)
                     Index Cond: (order_id = orders.order_id)
                     Index Searches: 7
                     Buffers: shared hit=21 read=7
         ->  Index Scan using products_pkey on products (actual rows=1.00 loops=13)
               Index Cond: (product_id = order_items.product_id)
               Index Searches: 13
               Buffers: shared hit=39
 Planning:
   Buffers: shared hit=238 read=1
(24 rows)
```

For each of the seven orders the index of `order_items` is searched from the root. That is 28 pages, four per order: three levels of the tree and the page with the lines. It is more work, and it grows, but how slowly! A tree whose nodes have some 300 entries needs three levels for up to $300^3=27$ million rows and four for 8 billion. A hundred times as many customers mean one more page per search. So for a few steps the difference is small, and only walks with very many steps make something of it. The note on modeling measures where that begins.

## Finding the start

The walk is cheap, but it has to start somewhere, and there Neo4j needs an index as much as anyone. For the number of the customer there is one. For the name there is none yet:

<!-- run: neo4j big -->
```sql
PROFILE MATCH (c:Customer) WHERE c.name = 'Alice' RETURN c.customer_id;
CREATE INDEX customer_name FOR (c:Customer) ON (c.name);
CALL db.awaitIndexes(60);
PROFILE MATCH (c:Customer) WHERE c.name = 'Alice' RETURN c.customer_id;
```
```text
+---------------+
| c.customer_id |
+---------------+
| 1             |
+---------------+

+------------------+----+----------------------------------+----------------+-------+---------+
| Operator         | Id | Details                          | Estimated Rows | Rows  | DB Hits |
+------------------+----+----------------------------------+----------------+-------+---------+
| +ProduceResults  |  0 | `c.customer_id`                  |           2500 |     1 |       0 |
| +Projection      |  1 | c.customer_id AS `c.customer_id` |           2500 |     1 |       1 |
| +Filter          |  2 | c.name = $autostring_0           |           2500 |     1 |   50000 |
| +NodeByLabelScan |  3 | c:Customer                       |          50000 | 50000 |   50001 |
+------------------+----+----------------------------------+----------------+-------+---------+

Total database accesses: 100002

1 row
0 rows
Added 1 index
0 rows
+---------------+
| c.customer_id |
+---------------+
| 1             |
+---------------+

+-----------------+----+---------------------------------------------------------+----------------+------+---------+
| Operator        | Id | Details                                                 | Estimated Rows | Rows | DB Hits |
+-----------------+----+---------------------------------------------------------+----------------+------+---------+
| +ProduceResults |  0 | `c.customer_id`                                         |             20 |    1 |       0 |
| +Projection     |  1 | c.customer_id AS `c.customer_id`                        |             20 |    1 |       1 |
| +NodeIndexSeek  |  2 | RANGE INDEX c:Customer(name) WHERE name = $autostring_0 |             20 |    1 |       2 |
+-----------------+----+---------------------------------------------------------+----------------+------+---------+

Total database accesses: 3

1 row
```

`NodeByLabelScan` fetches all 50,000 customers and `Filter` reads the name of each, 100,002 accesses in total. With the index there are 3. The word to look for in a plan is therefore `Scan`, and at the start of a walk there should be a `Seek`.

There is an even more expensive way, and it is a matter of eight letters. Whoever forgets the label asks for any node at all with this number, whether customer, book or order:

```sql
PROFILE MATCH (c {customer_id: 1}) RETURN c.name;
```
```text
+---------+
| c.name  |
+---------+
| "Alice" |
+---------+

+-----------------+----+----------------------------+----------------+---------+---------+
| Operator        | Id | Details                    | Estimated Rows | Rows    | DB Hits |
+-----------------+----+----------------------------+----------------+---------+---------+
| +ProduceResults |  0 | `c.name`                   |          52525 |       1 |       0 |
| +Projection     |  1 | c.name AS `c.name`         |          52525 |       1 |       1 |
| +Filter         |  2 | c.customer_id = $autoint_0 |          52525 |       1 | 1050500 |
| +AllNodesScan   |  3 | c                          |        1050500 | 1050500 | 1050501 |
+-----------------+----+----------------------------+----------------+---------+---------+

Total database accesses: 2101002

1 row
```

Now two million accesses are needed, although an index on `customer_id` exists. It belongs to the label `Customer`, and without the label Neo4j may not use it.

The plan also shows the estimated rows next to the real ones. With them the planner decides where to begin and in which direction to go. For the bestseller it is quite wrong:

```sql
PROFILE MATCH (:Product {product_id: 1090})<-[:CONTAINS]-(o) RETURN count(o);
PROFILE MATCH (:Order {order_id: 769903})-[c:CONTAINS]->(:Product {product_id: 1090}) RETURN count(c);
```
```text
+----------+
| count(o) |
+----------+
| 110495   |
+----------+

+----------------------+----+-----------------------------------------------------------------+----------------+--------+---------+
| Operator             | Id | Details                                                         | Estimated Rows | Rows   | DB Hits |
+----------------------+----+-----------------------------------------------------------------+----------------+--------+---------+
| +ProduceResults      |  0 | `count(o)`                                                      |              1 |      1 |       0 |
| +EagerAggregation    |  1 | count(o) AS `count(o)`                                          |              1 |      1 |       0 |
| +Expand(All)         |  2 | (anon_0)<-[:CONTAINS]-(o)                                       |           3641 | 110495 |  110496 |
| +NodeUniqueIndexSeek |  3 | UNIQUE anon_0:Product(product_id) WHERE product_id = $autoint_0 |              1 |      1 |       2 |
+----------------------+----+-----------------------------------------------------------------+----------------+--------+---------+

Total database accesses: 110498

1 row
+----------+
| count(c) |
+----------+
| 1        |
+----------+

+----------------------+----+-----------------------------------------------------------+----------------+------+---------+
| Operator             | Id | Details                                                   | Estimated Rows | Rows | DB Hits |
+----------------------+----+-----------------------------------------------------------+----------------+------+---------+
| +ProduceResults      |  0 | `count(c)`                                                |              1 |    1 |       0 |
| +EagerAggregation    |  1 | count(c) AS `count(c)`                                    |              1 |    1 |       0 |
| +Filter              |  2 | anon_1.product_id = $autoint_1 AND anon_1:Product         |              0 |    1 |       5 |
| +Expand(All)         |  3 | (anon_0)-[c:CONTAINS]->(anon_1)                           |              2 |    4 |       5 |
| +NodeUniqueIndexSeek |  4 | UNIQUE anon_0:Order(order_id) WHERE order_id = $autoint_0 |              1 |    1 |       2 |
+----------------------+----+-----------------------------------------------------------+----------------+------+---------+

Total database accesses: 12

1 row
```

It expects 3,641 orders, the average of all books, and there are 110,495. An average is all it knows about the number of relationships. In the second query this did no harm. The planner had two possible starts, compared the averages, and went from the order to its four books, 12 accesses instead of 110,000. Check this in your own plans when a node with very many relationships is involved.

![Database accesses for five small questions on a logarithmic scale: 3 for a name with an index, 12 from an order to the bestseller, 100,002 for a name without an index, 110,498 from the bestseller to its orders, and 2.1 million without a label](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/12_database_engines/05_neo4j_hits.svg)

## MERGE means the whole pattern

`CREATE` always creates. `MERGE` creates only what is not there yet, which is what you want when data arrives twice. But the unit it looks at is the whole pattern. An author is already in the graph, and now her book is added:

```sql
CREATE (:Author {name: 'Ada'});
MERGE (:Author {name: 'Ada'})-[:WROTE]->(:Book {title: 'Notes'});
MATCH (a:Author) RETURN a.name, COUNT { (a)-[:WROTE]->() } AS books;
```
```text
0 rows
Created 1 node, set 1 property, added 1 label
0 rows
Created 2 nodes, created 1 relationship, set 2 properties, added 2 labels
+----------------+
| a.name | books |
+----------------+
| "Ada"  | 0     |
| "Ada"  | 1     |
+----------------+

2 rows
```

There are two Adas. An Ada *who has written these Notes* did not exist, so Neo4j created everything in the pattern, including a second author. The right way is one `MERGE` for each node and then one for the relationship between the two you have found. And a constraint makes sure of it. On the number of a customer there is one in our shop, and the same mistake gets an error there:

```sql
MERGE (:Customer {customer_id: 1})-[:WISHES]->(:Product {product_id: 20});
MERGE (c:Customer {customer_id: 1})
MERGE (p:Product {product_id: 20})
MERGE (c)-[:WISHES]->(p);
```
```text
22N80: data exception - index entry conflict. Index entry conflict: Node(0) already exists with label `Customer` and property `customer_id` = 1.
  22N79: data exception - property uniqueness constraint violated. Property uniqueness constraint violated: Node(0) already exists with label `Customer` and property `customer_id` = 1.
0 rows
Created 1 relationship
```

`CREATE CONSTRAINT FOR (c:Customer) REQUIRE c.customer_id IS UNIQUE` also creates the index with which `MERGE` finds the node. And it protects in a case where care does not help: if two programs do the same `MERGE` at the same moment, then without a constraint [both may create the node](https://neo4j.com/docs/cypher-manual/current/clauses/merge/). So create the constraints before you load the first row.

## Who gets the last copy?

Neo4j has real transactions. What belongs together is committed together, and a crash leaves nothing half done. But the [isolation is read committed](https://neo4j.com/docs/operations-manual/current/database-internals/concurrent-data-access/), and reading does not lock anything. What this means for the stock of a book is tried out by [`graph_last_copies.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/12_database_engines/graph_last_copies.py). There are 100 copies, and eight clients keep trying to buy with this query, which looks harmless:

```text
MATCH (book:Product {product_id: 20}) WHERE book.stock > 0
SET book.stock = book.stock - 1 RETURN book.stock
```

<!-- run: neo4j big varies: number -->
```console
$ python -m graph_last_copies
check, then sell   106 sold, stock -6
lock, check, sell  100 sold, stock 0
```

More than 100 copies were sold, and the stock is below zero. The subtraction itself is safe, because for `SET book.stock = book.stock - 1` Neo4j locks the node before it reads. But the check `WHERE book.stock > 0` came earlier, without a lock. Several clients saw the last copy, and then they subtracted neatly one after the other. In PostgreSQL the same thought, `UPDATE ... WHERE stock > 0`, is [safe](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/04_double_booking_problem.md), as the condition is checked again after waiting.

The second line of the output uses the way out that the manual recommends. First write something to the node, anything, for a write takes the lock. Then check, and then sell:

```text
MATCH (book:Product {product_id: 20}) SET book.locked = true REMOVE book.locked
WITH book WHERE book.stock > 0
SET book.stock = book.stock - 1 RETURN book.stock
```

It is a strange piece of code, so leave a comment next to it, or somebody will tidy it up.

## Deleting a node that is in use

A relationship always needs both of its ends. So a book that is in orders cannot simply be deleted:

<!-- run: neo4j big -->
```sql
MATCH (p:Product {product_id: 20}) DELETE p;
```
```text
G1001: dependent object error - edges still exist
```

This is the foreign key of the graph, and it is there without having been declared. `DETACH DELETE` removes the node *and* all its relationships, without asking. For *SQL Practice* that would be 9,287 order lines, with their quantities and prices. In an example with three nodes this is practical. In a shop it is nearly always the wrong command, and a property such as `discontinued: true` is the right one.

## Memory and its limits

Two areas of memory matter. The **page cache** holds the files of the database, and as long as the graph fits into it, a db hit does not touch the disk. The **heap** is the memory of the Java program, in which the queries run. Both should be set, `server.memory.pagecache.size` and `server.memory.heap.max_size`, since the defaults are guesses about your machine. For this note they are 512 MB and 1 GB, and the shop needs about 300 MB on disk.

A query that collects too much, for example because it follows millions of paths and remembers each result, is stopped with "memory pool out of memory" when the limit for transactions is reached. Then the server lives on and only this query is lost. Do not begin by raising the limit. Look in the plan for the line where the rows explode, and put a `WITH DISTINCT` or a `LIMIT` before it.

## What is free and what is not

Neo4j comes in [two editions](https://neo4j.com/docs/operations-manual/current/introduction/), and many descriptions mix them up. The Community Edition is free software under the GPLv3, has the complete query language and transactions, and runs on one server. What it lacks, it says itself:

```sql
CREATE CONSTRAINT FOR (c:Customer) REQUIRE c.name IS NOT NULL;
CREATE DATABASE test;
CREATE ROLE clerk;
```
```text
51N27: system configuration or operation exception - not supported in this edition. Property existence constraint is not supported in community edition.
  50N11: general processing exception - constraint creation failed. Unable to create 'Constraint( type='NODE PROPERTY EXISTENCE', schema=(:Customer {name}), graphTypeDependence='INDEPENDENT' )'.
51N27: system configuration or operation exception - not supported in this edition. 'CREATE DATABASE' is not supported in community edition.
51N27: system configuration or operation exception - not supported in this edition. 'CREATE ROLE' is not supported in community edition.
```

There is one database for your data, uniqueness is the only constraint, and every user may do everything. A cluster that goes on when a server fails is also reserved for the Enterprise Edition. The same applies to a backup of the running server. In the Community Edition there is the dump, and it has a condition:

```console
$ neo4j-admin database dump neo4j --to-path=. 2>&1 | grep -o 'Failed to dump.*'
Failed to dump database 'neo4j': The database is in use. Stop database 'neo4j' and try again.
```

One has to stop the server for it, so the shop is closed during the backup, and what was written since then is lost in an accident. If the graph is a copy of data that lives in PostgreSQL, neither is bad, because it can be built anew. The importer that filled the graph for this note, `neo4j-admin database import`, takes CSV files and needs less than a minute for a million orders. If the graph is the only place where the data lives, you have to count the Enterprise Edition or the hosted Aura among the costs from the beginning.

## Who should use it?

Use Neo4j if your questions are walks, long ones or ones of unknown length, and if you want to be able to write down new ones quickly. Then Cypher is a pleasure, and the storage fits the question. For a list of open orders, a monthly report or the stock of a book it can do nothing that a relational database cannot do as well, and the example with the last copy shows that some of it asks for more care. The [comparison with PostgreSQL](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md#who-gets-further) has the numbers.

## Questions

<details>
<summary>1. A customer has 40 orders with 3 books each. How many db hits does the query at the beginning of this note need for him?</summary>

2 for finding him in the index. Then $1+40=41$ for the way to the orders, $40+120=160$ for the way to the books, and 120 for the titles. That makes 323. Try this with a customer of your choice. If the plan shows many more, something other than an `Expand` is at work.

</details>

<details>
<summary>2. A query begins with <code>MATCH (c:Customer), (p:Product)</code>, and the relationship between them comes only in the <code>WHERE</code>. What is the danger?</summary>

Two patterns without a connection give every combination, 50,000 customers times 500 books, 25 million rows. The plan shows it as `CartesianProduct`. If both sides are found by a unique number it is one row and harmless, and with a forgotten condition it is a catastrophe. Write the relationship into the pattern whenever there is one.

</details>

<details>
<summary>3. The two Adas have been in the graph for a year, and both have books now. What has to be done?</summary>

Choose one, connect the books of the other with her, delete the relationships of the other and then the node, all in one transaction. After that create the constraint. It cannot be created before, because it would find the duplicate and refuse. That refusal is also a good way to find out whether there are more of them.

</details>

<details>
<summary>4. Why does the check in <code>graph_last_copies.py</code> fail only a few times and not three hundred times?</summary>

It goes wrong only in the moment when the stock passes from 1 to 0. A client that reads after that sees 0 and stops. Only those who had read before the last commit and were still waiting for the lock can slip through, so at most seven of the eight. A test with one client never finds such a mistake, and in production it appears on the day of the big sale.

</details>
