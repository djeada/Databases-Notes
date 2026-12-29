# Types of NoSQL Databases

Alice has ordered two copies of *Database Basics* and one of *SQL Practice*. That is order 101 of our small bookshop. Four databases store it, and each of them sees something else. The first sees a name and some bytes. The second sees a form with fields and lists. The third sees a row in the sorted history of a customer. The fourth sees dots and lines.

What a database sees decides what you can ask it. This is the best way to tell the families of NoSQL databases apart, better than the names of the products, which come and go. This note stores the same three orders four times, asks the same questions, and shows where each family stops.

![Order 101 in four families: a key with unreadable bytes, a document with nested fields, a partition of rows sorted by date, and a graph of customer, order and books](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/10_nosql_databases/02_types_of_nosql_databases_families.svg)

## Key-value: a name and a box

A **key-value store** works like a cloakroom. You hand in a thing and get it back for its number. In Redis:

<!-- run: redis -->
```text
redis> SET order:101 '{"customer": "Alice", "items": [[10, 2], [20, 1]]}'
OK
redis> GET order:101
"{\"customer\": \"Alice\", \"items\": [[10, 2], [20, 1]]}"
redis> GET order:999
(nil)
```

The database finds the key through a hash table, no matter whether there are a thousand keys or a hundred million. What lies in the box is no concern of the database. It cannot tell you which orders contain book 20, and it cannot change the quantity of one line. Your program has to fetch the value, change it, and put it back as a whole. If two programs do this at the same time, one change is lost.

A pure key-value store such as [Memcached](https://docs.memcached.org/) ends here. Redis goes a step further. The value may be a list, a set, a hash or a sorted list, and there are commands that work inside of it. Here is Alice's cart as a hash, with the number of the book and the quantity:

```text
redis> HSET cart:1 10 2 20 1
(integer) 2
redis> HINCRBY cart:1 20 1
(integer) 2
redis> HGETALL cart:1
1) "10"
2) "2"
3) "20"
4) "2"
redis> EXPIRE cart:1 86400
(integer) 1
```

The quantity was raised inside the server, so nothing can be lost between reading and writing. The last command throws the cart away after a day.

It fits when the program always knows the key: the session of a visitor, a cart, a counter, a cached page. It does not fit as soon as you want to search by the content. You can keep a second key such as `orders_with:20`, but then your program is the one who must keep it correct. How to choose keys is described in the note on [key-value modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md), and the server in the note on [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md).

## Document: a form that can be read

A **document store** also saves an order under its number. But it understands the content:

<!-- run: mongo -->
```javascript
db.orders.insertMany([
  {_id: 101, customer: "Alice", order_date: ISODate("2025-01-10"), status: "completed",
   items: [{product_id: 10, title: "Database Basics", quantity: 2}, {product_id: 20, title: "SQL Practice", quantity: 1}]},
  {_id: 102, customer: "Alice", order_date: ISODate("2025-01-12"), status: "open",
   items: [{product_id: 10, title: "Database Basics", quantity: 1}]},
  {_id: 103, customer: "Bob", order_date: ISODate("2025-01-12"), status: "completed", gift_wrap: "stars",
   items: [{product_id: 20, title: "SQL Practice", quantity: 2}]}
]).acknowledged;
db.orders.find({"items.product_id": 20}, {customer: 1});
db.orders.updateOne({_id: 101, "items.product_id": 20}, {$inc: {"items.$.quantity": 1}}).modifiedCount;
```
```text
true
[ { _id: 101, customer: 'Alice' }, { _id: 103, customer: 'Bob' } ]
1
```

The question about book 20 is answered by the server, and an index on `items.product_id` makes it fast. One line has been changed without sending the whole order back and forth. Bob's order has a field that the others lack, and nobody had to change a table for it.

It fits when things are loaded and saved as a whole and look different from each other: orders, articles, products with different properties, answers to forms. It does not fit well when the same fact belongs to many documents. The title *SQL Practice* now stands in two orders, and if it changes, you must decide whether the old orders change too. Questions across everything, such as the revenue per author, are possible but need more work than in SQL. How to decide what goes into one document is the subject of the note on [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md).

[MongoDB](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/04_mongodb.md) is the best-known product. [CouchDB](https://docs.couchdb.org/en/stable/intro/overview.html) is spoken to over HTTP, and its copies may be changed independently of each other. It keeps both versions of a document that was changed in two places, until somebody decides. DynamoDB is counted here as well as among the key-value stores, and [Amazon itself](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html) names both.

## Wide-column: many short lists, sorted

A **wide-column store** looks like a table at first sight, and Cassandra even has a language that resembles SQL:

<!-- run: cassandra -->
```sql
CREATE TABLE orders_by_customer (
  customer_id int, order_date date, order_id int, status text, total_cents int,
  PRIMARY KEY ((customer_id), order_date, order_id)
) WITH CLUSTERING ORDER BY (order_date DESC, order_id DESC);
INSERT INTO orders_by_customer (customer_id, order_date, order_id, status, total_cents) VALUES (1, '2025-01-10', 101, 'completed', 5500);
INSERT INTO orders_by_customer (customer_id, order_date, order_id, status, total_cents) VALUES (1, '2025-01-12', 102, 'open', 1500);
INSERT INTO orders_by_customer (customer_id, order_date, order_id, status, total_cents) VALUES (2, '2025-01-12', 103, 'completed', 5000);
SELECT order_date, order_id, status, total_cents FROM orders_by_customer WHERE customer_id = 1;
```
```text
 order_date | order_id | status    | total_cents
------------+----------+-----------+-------------
 2025-01-12 |      102 |      open |        1500
 2025-01-10 |      101 | completed |        5500

(2 rows)
```

The primary key has two parts, and they do different work. The part in the inner parentheses, `customer_id`, is the **partition key**. It decides on which server the rows lie, and all orders of Alice lie together. The rest sorts the rows within this **partition**. So the newest orders of one customer are a single short reading from one place, whether the cluster has three servers or three hundred.

The other side of this is that little else can be asked. Which orders are open?

```sql
SELECT * FROM orders_by_customer WHERE status = 'open';
```
```text
InvalidRequest: Error from server: code=2200 [Invalid query] message="Cannot execute this query as it might involve data filtering and thus may have unpredictable performance. If you want to execute this query despite the performance unpredictability, use ALLOW FILTERING"
```

Cassandra refuses, because it would have to look at every row on every server. The usual answer is a second table, `orders_by_status`, which the program fills as well. You begin with the questions and make one table for each. That is the reverse of the way in which tables are designed for SQL.

It fits when a great many writes arrive and the questions are few and known: messages in a chat, measurements of devices, page views, the history of a customer. It does not fit when people want to explore the data, and it is too much machinery for a few gigabytes. See the notes on [wide-column modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md) and on [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md).

The name has led to two misunderstandings. "Wide-column" does not mean that the data are stored column by column. That is done by [column stores](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) such as ClickHouse, which are made for reports over billions of rows. And it does not mean that each row brings its own columns. In the ancestor of the family, Google's [Bigtable](https://docs.cloud.google.com/bigtable/docs/overview), and in HBase this is true: a row is a sorted collection of cells, and any row may have other ones. In Cassandra the columns are declared in the table, as you have seen, and a column without a value is simply not stored. If you need free names there, a column of the type `map` can hold them, but it is one column with a small collection in it.

## Graph: the lines are the data

In a **graph database** each customer, order and book is a **node**, and the connections between them are stored as **relationships** with a name and a direction. The shop asks: what could we recommend to Bob? Perhaps something from the orders of people who have bought the same book as he.

In Neo4j the question looks like the path that you would draw on paper. This is how the shop looks there. (The output comes from a separate run with Neo4j 2026.11.)

<!-- run: no -->
```cypher
CREATE (alice:Customer {name: "Alice"}), (bob:Customer {name: "Bob"}),
       (basics:Product {title: "Database Basics"}), (practice:Product {title: "SQL Practice"}),
       (o101:Order {order_id: 101}), (o102:Order {order_id: 102}), (o103:Order {order_id: 103}),
       (alice)-[:PLACED]->(o101), (alice)-[:PLACED]->(o102), (bob)-[:PLACED]->(o103),
       (o101)-[:CONTAINS {quantity: 2}]->(basics), (o101)-[:CONTAINS {quantity: 1}]->(practice),
       (o102)-[:CONTAINS {quantity: 1}]->(basics), (o103)-[:CONTAINS {quantity: 2}]->(practice);

MATCH (:Customer {name: "Bob"})-[:PLACED]->()-[:CONTAINS]->(shared:Product)
      <-[:CONTAINS]-()<-[:PLACED]-(other:Customer)-[:PLACED]->()-[:CONTAINS]->(tip:Product)
WHERE tip <> shared
RETURN DISTINCT other.name AS customer, tip.title AS recommendation;
```
```text
+------------------------------+
| customer | recommendation    |
+------------------------------+
| "Alice"  | "Database Basics" |
+------------------------------+
```

SQL can do this too. The same path is a chain of joins:

<!-- run: postgres -->
```sql
SELECT DISTINCT c.name AS customer, tip.title AS recommendation
FROM orders AS mine
JOIN order_items AS shared ON shared.order_id = mine.order_id
JOIN order_items AS same ON same.product_id = shared.product_id
JOIN orders AS theirs ON theirs.order_id = same.order_id AND theirs.customer_id <> mine.customer_id
JOIN customers AS c ON c.customer_id = theirs.customer_id
JOIN orders AS more ON more.customer_id = c.customer_id
JOIN order_items AS i ON i.order_id = more.order_id AND i.product_id <> shared.product_id
JOIN products AS tip ON tip.product_id = i.product_id
WHERE mine.customer_id = 2;
```
```text
 customer | recommendation
----------+-----------------
 Alice    | Database Basics
(1 row)
```

For a path with a fixed length both work. The graph begins to pay off when the length is not known: "how are these two accounts connected?", "which parts does this machine contain, with all the parts of the parts?" In SQL these need a [recursive query](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/09_hierarchical_data.md), and in Cypher a small star in the path.

It fits when the question is about connections over several steps: fraud, networks, recommendations, who may enter what through which group. It does not fit for sums over everything, and a graph is hard to divide among servers, since every cut goes through some lines. More about this in the notes on [graph modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md) and on [Neo4j](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/05_neo4j.md). Amazon Neptune is a service of the same kind and understands [three graph languages](https://docs.aws.amazon.com/neptune/latest/userguide/intro.html).

## The same questions, four answers

What does each family need for the daily questions of the shop?

| Question | Key-value | Document | Wide-column | Graph |
| --- | --- | --- | --- | --- |
| show order 101 | one read | one read | one read, if a table has this key | a node and its neighbors |
| the newest orders of Alice | a list of your own | an index | one read, sorted already | from Alice to her orders |
| orders with book 20 | a set of your own | an index | a second table | from the book to its orders |
| revenue per month | not in the server | a pipeline | a table of sums, filled by you | possible, but not its strength |
| what else did buyers of this book buy | not in the server | `$lookup`, laborious | a table made elsewhere | one path |

"Of your own" means that your program has to write this structure along with every order, and has to correct it when something goes wrong. The less a server knows about the content, the more your program must do. In exchange there is less in the server that could be slow.

Tables with SQL would have "a query" in every row. This is why most applications are well served by a relational database as the first one, and add one of the others for the question where it is much better.

## Not in the picture

A few more kinds are often counted among NoSQL. **Search engines** find documents by their words and sort them by how well they fit, see [Elasticsearch and OpenSearch](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md). **Time series databases** specialize in measurements with a time, and **vector databases** find pictures or texts of similar meaning. Both also exist as additions to other databases, for example as extensions of PostgreSQL.

The borders have become blurred anyway. PostgreSQL stores documents in a [`jsonb`](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/03_postgresql.md) column and can index their fields. MongoDB joins collections and searches along relationships with `$graphLookup`. So do not ask only "does it have this feature?", but "is this what it was built for?"

## What the family does not tell you

Many claims about "NoSQL" are really claims about single products, and often old ones. Three of them deserve a closer look.

*NoSQL has no transactions.* Every database here changes one thing in one step: one key, one document, one row, one node. For several things at once it depends on the product. MongoDB has transactions over [several documents](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md), [DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html) over several items, and in Neo4j [every access](https://neo4j.com/docs/operations-manual/current/database-internals/transaction-management/) happens in a transaction. In Redis `MULTI` runs several commands without anybody in between, but does not take them back if one of them fails.

*NoSQL is eventually consistent.* Whether you may read an old value is mostly a setting, and often one for each single request. The note on [consistency settings](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/09_consistency_transactions_and_replication.md) tries it out.

*NoSQL scales, SQL does not.* Key-value and wide-column stores are easy to spread over many servers, because each question names the key and thus the server. The questions that they refuse are just those that would have to ask all servers. A relational database that is only asked by key can be [divided](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) as well. It is the questions that scale, not the family.

## Questions

<details>
<summary>1. The shop has 100,000 products with very different properties: books have an ISBN, lamps have a wattage, shoes have a size. Which family fits, and is a relational database out of the question?</summary>

The document store fits: each product is one document with its own fields, is read as a whole, and can be found by its properties. A relational database is not out of the question. The common fields go into columns, and the special ones into a `jsonb` column with an index. If the shop already uses PostgreSQL, this saves a second database.

</details>

<details>
<summary>2. In Cassandra, a colleague makes the status the partition key of the orders: <code>PRIMARY KEY ((status), order_date, order_id)</code>. Now the query for open orders works. What is wrong?</summary>

There are only a few different values, so there are only a few partitions. All completed orders of all years lie in a single one, on the same servers, and it grows forever. The strength of the family, spreading rows over many servers, is gone. A better key has many values, for example the status together with the day.

</details>

<details>
<summary>3. A game keeps the points of 5 million players and shows the best ten and the rank of the player. Would you put the points under one key per player?</summary>

Then "the best ten" would mean reading 5 million keys. The question is about the order of all players, so the structure must know this order. Redis has the sorted set for it: `ZADD` sets the points, `ZRANGE` with `REV` returns the best, and `ZREVRANK` gives the rank, all without looking at every player. In SQL an index on the points gives the best ten at once, but the rank has to be counted.

</details>

<details>
<summary>4. "We store people and their friendships, so we need a graph database." What would you ask back?</summary>

What will be asked. "Show the friends of Alice" is one step, and a table with two columns and an index does it perfectly well. "Friends of friends" is two steps and still an ordinary join. Only when paths of unknown length or many steps are the daily work is a graph database worth learning and running. Nearly all data are connected somehow, and that alone is no reason.

</details>
