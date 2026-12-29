# Types of Databases

The bookshop has grown. It has had a million orders in three years, and now its website asks the database three things at almost the same time. Show order number 769903. Put one more copy into the basket of this visitor. And how many copies of each book have we sold so far?

The program [`three_questions.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/01_introduction_to_databases/three_questions.py) puts these questions to three databases on the same computer, with the same orders in them, and measures how long each answer takes. First PostgreSQL:

<!-- run: postgres big varies: number -->
```console
$ python -m three_questions
PostgreSQL  one order         0.08 ms
PostgreSQL  all orders      566.31 ms
PostgreSQL  one change        0.34 ms
```

Then DuckDB:

<!-- run: python big varies: number -->
```console
$ python -m three_questions
DuckDB      one order         0.84 ms
DuckDB      all orders       23.93 ms
DuckDB      one change        2.36 ms
```

And Redis:

<!-- run: redis varies: number -->
```console
$ python -m three_questions
Redis       one order         0.07 ms
Redis       all orders    6,171.23 ms
Redis       one change        0.07 ms
```

![The nine times on a logarithmic axis. For one order and for one change Redis is first, then PostgreSQL, then DuckDB. For the question about all orders the sequence is reversed](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/02_types_of_databases_times.svg)

Which one is the fastest database? The question has no answer. Redis finds an order in less than a tenth of a millisecond, and then needs many seconds for the sum. DuckDB is some twenty times as fast as PostgreSQL with the sum, and about ten times as slow with the single order. None of the three is badly written. They have put the same data in a different arrangement, and an arrangement is good for some questions and bad for others.

You know this from the kitchen. If the plates stand with the plates and the cups with the cups, it is easy to count the cups. If each shelf holds the breakfast things of one person, breakfast is quickly on the table, and counting cups means opening every door. What lies together can be fetched together. The kinds of databases differ in what they put together, and most of their other properties follow from it.

## One order in five shapes

Order 101 from the small shop: Alice has bought two copies of *Database Basics* and one of *SQL Practice*. Here are five ways to store that.

![Order 101 as rows in four tables, as one document, as a key with a value, as columns that are stored one after the other, and as a graph with arrows from Alice to the order and from the order to two books](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/01_introduction_to_databases/02_types_of_databases_shapes.svg)

The rest of this note goes through them. It gives an overview and one small example each. Every kind has notes of its own later on.

## Tables

**Relational databases** store tables, and tie them together with numbers. PostgreSQL, MySQL, SQLite, SQL Server and Oracle belong here. Each fact stands in one place, and an order is put together when somebody asks for it:

<!-- run: sqlite -->
```sql
SELECT o.order_id, c.name, i.quantity, p.title
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN order_items AS i ON i.order_id = o.order_id
JOIN products AS p ON p.product_id = i.product_id
WHERE o.order_id = 101;
```
```text
╭──────────┬───────┬──────────┬─────────────────╮
│ order_id │ name  │ quantity │      title      │
╞══════════╪═══════╪══════════╪═════════════════╡
│      101 │ Alice │        2 │ Database Basics │
│      101 │ Alice │        1 │ SQL Practice    │
╰──────────┴───────┴──────────┴─────────────────╯
```

The strength of this arrangement is that no question has been preferred. The same four tables answer "what is in order 101", "who has bought *SQL Practice*" and "how much did we sell in January", and also the question that somebody will invent next year. In addition the database watches over the rules, for example that every order belongs to an existing customer.

The price is that the pieces of an order lie in different places and have to be collected. With an [index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) that is quick, as we have seen, about a tenth of a millisecond for one order out of a million. How to make tables is the subject of the [next chapter](https://github.com/djeada/Databases-Notes/blob/main/notes/02_database_design/01_requirements_analysis.md), and the language SQL has [its own](https://github.com/djeada/Databases-Notes/blob/main/notes/03_sql/01_intro_to_sql.md).

## Documents

A **document database** such as MongoDB stores the order in one piece, as it would stand on a delivery note. Lists and smaller parts may be nested inside:

<!-- run: mongo -->
```javascript
db.orders.insertOne({
  _id: 101,
  date: "2025-01-10",
  customer: {id: 1, name: "Alice"},
  items: [
    {product_id: 10, title: "Database Basics", quantity: 2},
    {product_id: 20, title: "SQL Practice", quantity: 1}
  ]
});
db.orders.findOne({"items.title": "SQL Practice"});
```
```text
{ acknowledged: true, insertedId: 101 }
{
  _id: 101,
  date: '2025-01-10',
  customer: { id: 1, name: 'Alice' },
  items: [
    { product_id: 10, title: 'Database Basics', quantity: 2 },
    { product_id: 20, title: 'SQL Practice', quantity: 1 }
  ]
}
```

The query looks inside the list, so the database understands what it stores. No collecting is needed, since everything about the order lies together. And no two documents need to have the same fields. A printed book can have a number of pages and an audio book a speaker, without anybody changing a table first.

But the title stands in every order that contains the book, and the name "Alice" in each of her orders. If a title is corrected, all these copies have to be found, which is the problem from the [first note](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/01_databases_intro.md) again. So the arrangement is good for things that are read as a whole and belong to nobody else. Where a document should end is the question of the note on [document modeling](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/05_document_modeling.md).

## A key and a value

A **key-value store** is the simplest of all. It is a cloakroom: you hand in a number and get what belongs to it. Redis keeps everything in memory, and its values can be texts, but also lists or small tables:

<!-- run: redis -->
```text
redis> SET session:7f3a1c '{"customer_id": 1}' EX 900
OK
redis> GET session:7f3a1c
"{\"customer_id\": 1}"
redis> TTL session:7f3a1c
(integer) 900
redis> HSET basket:7f3a1c 10 2 20 1
(integer) 2
redis> HINCRBY basket:7f3a1c 20 1
(integer) 2
redis> HGETALL basket:7f3a1c
1) "10"
2) "2"
3) "20"
4) "2"
```

The visitor with the code `7f3a1c` is Alice, and after 900 seconds the database forgets this by itself. In her basket are two copies of book 10, and after one more click also two of book 20. This is what such a store is made for: small things with a name, read and changed very often, and no disaster if one is lost.

"Which visitors have book 20 in their basket?" is a question that the cloakroom attendant cannot answer without looking at every coat. That is what took so long in the experiment. The program had to fetch all orders and do the sum itself. (For the single change the comparison flatters Redis a little. PostgreSQL reports it as done when it is safe on the disk, and Redis usually earlier.)

DynamoDB, a service of Amazon, belongs to this family as well, although it can do more than look up a key. More about it in the notes on [keys and values](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/06_key_value_modeling.md) and on [Redis](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/10_redis.md).

## Column by column

DuckDB and ClickHouse look like PostgreSQL from the outside. They have tables, and one asks them in SQL. The difference is in the files. An ordinary table is stored row by row, and a **column store** writes first all numbers of the first column, then all of the second, and so on. To add up the quantities it reads two columns and leaves the others alone. In a column the neighbors also resemble each other, so they can be compressed well.

To show a single order, or to change one, it has to look into every column, and so it is slow with the small tasks of a website. Such databases are used for reports over many rows, beside a relational one that runs the shop. The note on [row and column storage](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md) measures the difference in detail.

## Wide rows

**Wide-column stores** such as [Cassandra](https://cassandra.apache.org/doc/5.0/cassandra/architecture/overview.html) and [HBase](https://hbase.apache.org/docs/datamodel) have a confusing name, because they have nothing to do with the column stores above. They store rows, and the row is cut to fit one page of the website. For "the activity of a customer in a month, newest first" there is a table in which exactly these entries lie side by side, already sorted, on one of many servers. The program names the customer and the month, and the answer comes from a single place, no matter how many servers there are.

Another page, such as "all activity around one book", needs a second table with the same data in another order, and the program has to fill both. That is worth it if there is too much to write for one server. The [note on wide columns](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/07_wide_column_modeling.md) builds such tables, and the one on [Cassandra](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/11_cassandra.md) looks inside the servers.

## Arrows

A **graph database** such as Neo4j stores things and the arrows between them, and its questions are walks. Which customers have bought a book that Alice has bought too? From Alice to her orders, to the books in them, back to other orders and to their customers. In SQL each step along an arrow is a join:

<!-- run: sqlite -->
```sql
SELECT DISTINCT other.name, book.title
FROM orders AS hers
JOIN order_items AS bought ON bought.order_id = hers.order_id
JOIN products AS book      ON book.product_id = bought.product_id
JOIN order_items AS also   ON also.product_id = book.product_id
JOIN orders AS theirs      ON theirs.order_id = also.order_id
JOIN customers AS other    ON other.customer_id = theirs.customer_id
WHERE hers.customer_id = 1 AND other.customer_id <> 1;
```
```text
╭──────┬──────────────╮
│ name │    title     │
╞══════╪══════════════╡
│ Bob  │ SQL Practice │
╰──────┴──────────────╯
```

That still works well. If you go on to the books of these customers and *their* readers, the list of joins grows with every step, and if the number of steps is not known beforehand, it becomes awkward. For such questions a graph database has a language that describes a path, and it stores the arrows so that following one needs no search. Typical uses are recommendations, networks of friends, and the search for circles in payments. The [note on graphs](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/08_graph_modeling.md) shows when this pays and when the joins are good enough.

## Some more

A **search engine** such as Elasticsearch or OpenSearch turns texts around. For each word it keeps the list of texts in which the word occurs, and it sorts the hits by how well they fit. It is filled from another database and answers the search box of the shop ([more](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/12_elasticsearch_and_opensearch.md)).

A **vector database** looks for things that are similar in meaning. A program from the field of machine learning turns each description into a long list of numbers, and texts with a similar meaning get lists that lie close to each other. The database finds the nearest ones. There are products for this alone, and there are extensions for the ones that you have, for example [pgvector](https://github.com/pgvector/pgvector) for PostgreSQL.

Before the relational databases there were others, with records in trees or in chains. Some of them are still in use. What was wrong with them is worth knowing, because the same difficulty comes back with documents. It is told in the note on [data models](https://github.com/djeada/Databases-Notes/blob/main/notes/01_introduction_to_databases/04_data_models.md).

## Three questions that are easily mixed up

"In-memory", "distributed" and "document" are often listed side by side as types of databases. They are answers to different questions.

| Question | Possible answers |
|---|---|
| What does the data look like to the program? | tables, documents, keys, wide rows, a graph |
| How does it lie in the files? | row by row, column by column, only in memory |
| Where does the program run? | inside your own program, on a server, on many servers, at a cloud provider |

Every combination occurs. SQLite and DuckDB both have tables and both run inside your program, but one stores rows and the other columns. PostgreSQL can be a process on your laptop or a service that you rent. And the borders between the families are not walls. Here is SQLite, a relational database, with a document in a column:

```sql
ALTER TABLE products ADD COLUMN details TEXT;
UPDATE products SET details = '{"pages": 240, "language": "en"}' WHERE product_id = 10;
UPDATE products SET details = '{"minutes": 180, "speaker": "Sam"}' WHERE product_id = 20;
SELECT title, details ->> 'pages' AS pages, details ->> 'speaker' AS speaker FROM products;
```
```text
╭──────────────────────┬───────┬─────────╮
│        title         │ pages │ speaker │
╞══════════════════════╪═══════╪═════════╡
│ Database Basics      │   240 │ NULL    │
│ SQL Practice         │ NULL  │ Sam     │
│ History of Computing │ NULL  │ NULL    │
╰──────────────────────┴───────┴─────────╯
```

So a few fields that differ from book to book are no reason to change the database. PostgreSQL and MySQL can do this too, and MongoDB has something like a join and transactions over several documents.

**NoSQL** is the collective name for all the families without tables. It says what they are not, and nothing about what they have in common, because that is little. Sentences like "NoSQL is faster" or "SQL cannot grow" are therefore neither right nor wrong but empty. Ask which product and which question is meant. **NewSQL** or **distributed SQL** is the name for relational databases that spread their tables over many servers by themselves, such as CockroachDB and Google Spanner. They have a [note](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/14_distributed_sql.md) of their own.

## What should the shop take?

One relational database, and for a long time nothing else. Look at the first table of times again. PostgreSQL was not the first in any line, but it was never bad: about a tenth of a millisecond, a third of a millisecond, half a second. A shop can live with that, and it needs only one system for everything.

Each further database costs more than its price. It needs somebody who knows it, its own backup, its own passwords and its own alarm at night. Above all, the same order is then in two places, and [something has to keep them equal](https://github.com/djeada/Databases-Notes/blob/main/notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md). A second database is right when a certain question is asked often, has been measured and found too slow, and cannot be helped with an index or a stored result. For our shop this would probably be the baskets first and the reports second. The note on [choosing a database](https://github.com/djeada/Databases-Notes/blob/main/notes/12_database_engines/07_choosing_database.md) goes through this decision step by step.

There are exceptions. If you store measurements from a million sensors, or the pages of a search engine, you know from the first day that one server will not do. But then you also know the question, and this is where the choice should start.

## Questions

<details>
<summary>1. In the experiment Redis keeps each order as a text such as <code>10x2 20x1</code>. How could you store the sales so that Redis answers the question about all orders in a millisecond, and what do you pay for it?</summary>

Keep a second entry that already is the answer: a hash `sold` with one field for each book, to which every purchase adds its copies. Reading 500 numbers under one key is quick. The price is that every purchase, every cancellation and every correction now has to change two entries, and that the next question, for example the sales of last month, was not foreseen and needs a third. This is typical of the family. The questions have to be known before the data are stored.

</details>

<details>
<summary>2. An online newspaper stores its articles. Each has a headline, a text, some pictures with captions, and a list of authors. Which kind of database fits, and what would you do with the authors?</summary>

An article is read as a whole, its pictures belong to it alone, and it looks different from the next one. That is a good document. The authors are different. They write many articles, they have a page of their own, and one day one of them changes her name. So the document should hold their numbers, and the authors a collection of their own. Tables would do as well. A newspaper with a few thousand articles would notice no difference in speed.

</details>

<details>
<summary>3. A colleague says: "We take a document database, then we need no schema." What do you answer?</summary>

Then the schema is in the programs. The code that prints an invoice expects a field `items` with a `quantity` in each entry, whether the database checks this or not. If one version of the website has written `qty`, the invoice comes out wrong, and nobody gets an error message when the document is stored. What one gains is that a new field needs no change of a table. MongoDB can also be told to check the documents, and that is a good idea once their form has settled.

</details>

<details>
<summary>4. The times for "one order" were measured on one computer with the database and the program side by side. What changes if the database stands in another building?</summary>

Every question then travels through the network, perhaps half a millisecond there and back. PostgreSQL takes 0.6 ms instead of 0.1, and Redis 0.57 instead of 0.07, so the visible difference between them almost vanishes. How often the program asks becomes more important than which database it asks. The question about all orders hardly changes in PostgreSQL and DuckDB, because only 500 numbers travel. With Redis all orders have to travel.

</details>
