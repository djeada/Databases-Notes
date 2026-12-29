# Clustered Tables, Heaps, and Why Neighbors Matter

Noah Brown, customer 4, opens the page "my orders". He has ordered 360 times in three years. An order takes 52 bytes in PostgreSQL, so his whole history would fit on three pages of 8 kB. The database touches 347.

The index is not to blame. It finds the 360 addresses on three pages. The other 344 are pages of the table, one for almost every order, because the orders lie in the table as they came in, and between two orders of Noah there are some 3,000 of other people. How the rows of a table are arranged decides how much a query costs that wants many of them, and it is a decision that MySQL makes for you, SQL Server asks you about, and PostgreSQL does not offer.

This note measures the 344, shows the same query on a table that is arranged by customer, and then adds up what that arrangement costs elsewhere.

## The heap

PostgreSQL puts a new row where there is room, usually at the end of the file. A table without any order of its own is called a **heap**. We add an index on the customer and ask for Noah's orders:

<!-- run: postgres big -->
```sql
CREATE INDEX orders_customer ON orders (customer_id);
SELECT count(*) AS orders, count(DISTINCT (ctid::text::point)[0]) AS pages
FROM orders WHERE customer_id = 4;

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT * FROM orders WHERE customer_id = 4;
```
```text
CREATE INDEX
 orders | pages
--------+-------
    360 |   344
(1 row)

                               QUERY PLAN
-------------------------------------------------------------------------
 Bitmap Heap Scan on orders (actual rows=360.00 loops=1)
   Recheck Cond: (customer_id = 4)
   Heap Blocks: exact=344
   Buffers: shared hit=347
   ->  Bitmap Index Scan on orders_customer (actual rows=360.00 loops=1)
         Index Cond: (customer_id = 4)
         Index Searches: 1
         Buffers: shared hit=3
 Planning:
   Buffers: shared hit=39
(10 rows)
```

(`ctid` is the address of a row, the number of its page and its place there, as in the note on [database pages](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md).)

The picture shows the table with one small square for each page, on the left as it is, and on the right as it would be if the rows were arranged by customer.

![The pages of the table orders as small squares: arranged by arrival, the 360 orders of customer 4 are sprinkled over 344 of 6,370 pages, arranged by customer they fill three](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality_map.svg)

Could we have known the 344 in advance? The table has $N=6370$ pages. If the orders of a customer are spread at random, a certain page misses one particular order with probability $1-1/N$ and all $k$ of them with probability $(1-1/N)^k$. The expected number of pages that hold at least one is therefore

$$
P=N\left(1-\left(1-\frac1N\right)^k\right) .
$$

For $k=360$ this gives $6370\cdot(1-0.9450)=350$. The formula has two simple ends. As long as $k$ is much smaller than $N$, it gives nearly $k$: one page for each row. And with a few times $N$ rows it approaches $N$: the whole table. The best customer of the shop has 4,493 orders, which is 0.45% of the table, and they lie on half of its pages.

![Pages touched for all orders of one customer against the number of orders, on double logarithmic axes: in the heap the measured customers follow the formula, about one page per order, in a table arranged by customer up to 157 orders share a page](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/05_storage_and_indexing/09_clustered_indexes_heap_tables_and_row_locality_pages.svg)

For a heap there is only one lucky case, namely that the order of arrival is the order you ask for. All orders of one day lie next to each other, because they arrived together. This is what the word **locality** means: rows that are used together lie together.

## The table as an index

MySQL's engine InnoDB has no heap. It stores each table as a B-tree on its primary key, and the leaves hold not addresses but the complete rows. The [manual](https://dev.mysql.com/doc/refman/9.7/en/innodb-index-types.html) calls this the **clustered index**. The rows are thus always arranged by the primary key, and who chooses the key chooses the arrangement. Here is a second copy of the orders in which the customer comes first:

<!-- run: mysql big -->
```sql
CREATE TABLE orders_by_customer (
    customer_id INTEGER NOT NULL,
    order_id    INTEGER NOT NULL,
    order_date  DATE NOT NULL,
    status      VARCHAR(20) NOT NULL,
    PRIMARY KEY (customer_id, order_id)
);
INSERT INTO orders_by_customer
SELECT customer_id, order_id, order_date, status FROM orders ORDER BY order_id;
```

Both tables give the same answers:

```sql
SELECT count(*), min(order_date), max(order_date) FROM orders WHERE customer_id = 4;
SELECT count(*), min(order_date), max(order_date) FROM orders_by_customer WHERE customer_id = 4;
```
```text
+----------+-----------------+-----------------+
| count(*) | min(order_date) | max(order_date) |
+----------+-----------------+-----------------+
|      360 | 2023-01-03      | 2025-12-31      |
+----------+-----------------+-----------------+
1 row in set

+----------+-----------------+-----------------+
| count(*) | min(order_date) | max(order_date) |
+----------+-----------------+-----------------+
|      360 | 2023-01-03      | 2025-12-31      |
+----------+-----------------+-----------------+
1 row in set
```

InnoDB counts every visit to a page. We read this counter three times, before the query on the ordinary table with its index on `customer_id`, between the two queries, and after the one on the new table:

<!-- run: mysql big varies: /\| +\d+ \| +\d+ \|/ -->
```sql
SET @a = (SELECT variable_value FROM performance_schema.global_status
          WHERE variable_name = 'Innodb_buffer_pool_read_requests');
SELECT max(status) FROM orders WHERE customer_id = 4;
SET @b = (SELECT variable_value FROM performance_schema.global_status
          WHERE variable_name = 'Innodb_buffer_pool_read_requests');
SELECT max(status) FROM orders_by_customer WHERE customer_id = 4;
SET @c = (SELECT variable_value FROM performance_schema.global_status
          WHERE variable_name = 'Innodb_buffer_pool_read_requests');
SELECT @b - @a AS visits_by_arrival, @c - @b AS visits_by_customer;
```
```text
Query OK, 0 rows affected

+-------------+
| max(status) |
+-------------+
| open        |
+-------------+
1 row in set

Query OK, 0 rows affected

+-------------+
| max(status) |
+-------------+
| open        |
+-------------+
1 row in set

Query OK, 0 rows affected

+-------------------+--------------------+
| visits_by_arrival | visits_by_customer |
+-------------------+--------------------+
|              1450 |                 17 |
+-------------------+--------------------+
1 row in set
```

The server's own work in the background adds a few to each number, so they may change a little from run to run, but not the factor of 85 between them. In the new table the search goes down the tree once, to the first order of customer 4, and the other 359 stand behind it on the same page and the next two.

## Why four visits for each order?

The larger number deserves a second look, since it is larger than the 347 of PostgreSQL. The secondary index of InnoDB does not know where a row is. For each customer it holds the primary keys of the orders, and each of them has to be searched in the tree of the table, from the root down over three levels. Together with the return to the page of the secondary index that makes about four visits for each order. In a heap it is one.

The visits are cheap as long as the pages are in memory, and the upper levels always are. What has to come from the disk is the same in both cases, one leaf or one page of the heap for each order. Still, a query that uses a secondary index and wants many rows has to work harder in InnoDB, and [covering indexes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md) are worth more there.

Why does InnoDB not store the address? Because rows in a B-tree move. When a page splits, half of its rows get a new place, and every index of the table would have to be corrected. The primary key stays the same. PostgreSQL has the opposite trouble. There a row that is changed gets a [new address](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md), and if no room was left on its page, every index needs a new entry, also those on columns that have not changed.

## The key is copied into every index

This has a consequence that surprises many people. In InnoDB the primary key stands in every secondary index, once for each row. The next example stores a quarter of the orders three times. The first copy has the integer as its primary key. The second has a random UUID, packed into 16 bytes, and the third has the same UUID as a text of 36 letters:

<!-- run: mysql big -->
```sql
CREATE TABLE key_integer (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL, order_date DATE NOT NULL, status VARCHAR(20) NOT NULL,
    KEY (customer_id)
);
CREATE TABLE key_uuid_binary (
    id BINARY(16) PRIMARY KEY,
    customer_id INTEGER NOT NULL, order_date DATE NOT NULL, status VARCHAR(20) NOT NULL,
    KEY (customer_id)
);
CREATE TABLE key_uuid_text (
    id CHAR(36) CHARACTER SET ascii PRIMARY KEY,
    customer_id INTEGER NOT NULL, order_date DATE NOT NULL, status VARCHAR(20) NOT NULL,
    KEY (customer_id)
);
INSERT INTO key_integer
SELECT * FROM orders WHERE order_id <= 250000 ORDER BY order_id;
INSERT INTO key_uuid_binary
SELECT unhex(left(sha2(order_id, 256), 32)), customer_id, order_date, status
FROM orders WHERE order_id <= 250000 ORDER BY order_id;
INSERT INTO key_uuid_text
SELECT bin_to_uuid(unhex(left(sha2(order_id, 256), 32))), customer_id, order_date, status
FROM orders WHERE order_id <= 250000 ORDER BY order_id;
```

The function `sha2` stands in for a random number and gives the same one in every run. InnoDB keeps statistics about its trees, from which we take the number of leaf pages:

```sql
ANALYZE TABLE key_integer, key_uuid_binary, key_uuid_text;
SELECT table_name, if(index_name = 'PRIMARY', 'the table', 'the index') AS tree,
       stat_value AS leaf_pages, round(250000 / stat_value) AS rows_per_page
FROM mysql.innodb_index_stats
WHERE table_name LIKE 'key%' AND stat_name = 'n_leaf_pages'
ORDER BY tree DESC, stat_value;
```
```text
+----------------------+---------+----------+----------+
| Table                | Op      | Msg_type | Msg_text |
+----------------------+---------+----------+----------+
| shop.key_integer     | analyze | status   | OK       |
| shop.key_uuid_binary | analyze | status   | OK       |
| shop.key_uuid_text   | analyze | status   | OK       |
+----------------------+---------+----------+----------+
3 rows in set

+-----------------+-----------+------------+---------------+
| table_name      | tree      | leaf_pages | rows_per_page |
+-----------------+-----------+------------+---------------+
| key_integer     | the table |        650 |           385 |
| key_uuid_binary | the table |       1176 |           213 |
| key_uuid_text   | the table |       1635 |           153 |
| key_integer     | the index |        263 |           951 |
| key_uuid_binary | the index |        520 |           481 |
| key_uuid_text   | the index |       1017 |           246 |
+-----------------+-----------+------------+---------------+
6 rows in set
```

Take the table first. A row has 35 bytes besides its key, so it needs 39 with the integer, 51 with the binary UUID and 71 with the text. InnoDB fills 15/16 of a page when the keys grow, and then 385 rows of the first kind would fit, 300 of the second and 215 of the third. With the integer it is so. The two UUIDs reach only 71% of that, because random keys split the pages in the middle and leave them [about 69% full](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md#growing-keys-and-random-keys). In PostgreSQL this happens to the index of the primary key alone. Here it happens to the whole table.

The index on the customer then pays a second time. An entry has 9 bytes besides the copy of the primary key, so 13, 25 or 45 bytes, and the index with the text is four times as large as the one with the integer. A table with five secondary indexes carries five copies of the 36 letters for every row. If there must be a UUID as the primary key in MySQL, take 16 bytes and a version that grows with time.

## Which arrangement is worth it?

The table `orders_by_customer` answered Noah's question with a hundredth of the page visits. It has two weak points. An order cannot be found by its number any more, unless one adds an index on `order_id`. And the new orders of a day no longer go to the end of the table but to as many places as there are customers who have ordered. Its keys arrive in random order, so its pages are filled like those of the UUIDs.

So the arrangement by customer suits a table that is mostly read by customer and in which each customer has many rows, such as messages, bookings on an account or measured values of a device. It does not suit a table that is mostly written to. For `orders` most shops keep the growing number, and they are right: a customer looks at the last twenty orders, not at all 360, and twenty pages are quickly read.

Sometimes both come for free. The table `order_items` has the primary key `(order_id, line_number)`. New lines belong to new orders, so the keys grow, and all lines of an order lie next to each other. Whenever a table is a part of another one, a key that begins with the number of the whole is a good choice in InnoDB.

In every case the clustering key should be short, because it is copied, and it should never change. Changing it means that the row moves to another page and that all secondary indexes need new entries. An e-mail address fails on both counts.

If one declares no primary key at all, InnoDB takes the first unique index without empty values, and if there is none, it adds a [hidden number of 6 bytes](https://dev.mysql.com/doc/refman/9.7/en/innodb-index-types.html) and arranges the table by that. The table is then a heap in effect, with the longer way of a B-tree.

## PostgreSQL can tidy up once

PostgreSQL has a command `CLUSTER`, and the name leads many people astray. It writes the table anew in the order of an index. What comes later goes where there is room, as before:

<!-- run: postgres big -->
```sql
CLUSTER orders USING orders_customer;
SELECT count(*) AS orders, count(DISTINCT (ctid::text::point)[0]) AS pages
FROM orders WHERE customer_id = 4;

INSERT INTO orders
SELECT order_id + 1000000, customer_id, order_date + 1096, 'completed'
FROM orders WHERE order_id <= 100000 ORDER BY order_id;
SELECT count(*) AS orders, count(DISTINCT (ctid::text::point)[0]) AS pages
FROM orders WHERE customer_id = 4;
```
```text
CLUSTER
 orders | pages
--------+-------
    360 |     3
(1 row)

INSERT 0 100000
 orders | pages
--------+-------
    388 |    31
(1 row)
```

From 344 pages to 3, and after a hundred thousand new orders, 28 of them from Noah, back up to 31. The advantage wears off with one page for each new row. Meanwhile the command locks the table for reading and writing until it is done, and it needs [room on the disk](https://www.postgresql.org/docs/18/sql-cluster.html) for a second copy of the table and its indexes. That is acceptable for an archive that no longer changes, or once a year at night. For a table that lives, a covering index does more, or [partitions](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md) that at least keep the rows of one month together.

PostgreSQL notices whether a column happens to agree with the arrangement of the table. `ANALYZE` stores a number between $-1$ and 1, the correlation, and the planner uses it to estimate how many pages an index scan will touch:

```sql
ANALYZE orders;
SELECT attname, round(correlation::numeric, 2) AS correlation FROM pg_stats WHERE tablename = 'orders';
```
```text
ANALYZE
   attname   | correlation
-------------+-------------
 order_id    |        0.25
 customer_id |        0.83
 order_date  |        0.25
 status      |        0.93
(4 rows)
```

Before the `CLUSTER` it was 1 for `order_id` and 0 for `customer_id`. A column with a correlation near 1 is also the case for the tiny [BRIN index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md).

## SQLite: one tree or two

SQLite arranges an ordinary table by a hidden integer, the rowid. If the table has an `INTEGER PRIMARY KEY`, this is the rowid, and a search by it goes straight to the row. Any other primary key becomes a second tree that leads to the rowid. For `order_items`, whose key has two columns, that is a detour, and the clause `WITHOUT ROWID` removes it:

<!-- run: sqlite big -->
```sql
CREATE TABLE order_items_one_tree (
    order_id         INTEGER NOT NULL,
    line_number      INTEGER NOT NULL,
    product_id       INTEGER NOT NULL,
    quantity         INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    PRIMARY KEY (order_id, line_number)
) WITHOUT ROWID;
INSERT INTO order_items_one_tree SELECT * FROM order_items ORDER BY order_id, line_number;

SELECT name, count(*) AS pages, round(count(*) * 4096 / 1e6, 1) AS megabytes
FROM dbstat WHERE name LIKE '%order_items%' GROUP BY name;
```
```text
╭────────────────────────────────┬───────┬───────────╮
│              name              │ pages │ megabytes │
╞════════════════════════════════╪═══════╪═══════════╡
│ order_items                    │  8741 │      35.8 │
│ order_items_one_tree           │  8413 │      34.5 │
│ sqlite_autoindex_order_items_1 │  6817 │      27.9 │
╰────────────────────────────────┴───────┴───────────╯
```

One tree of 34 MB instead of a table and an index with 64 MB together, and each search saves the second descent. The [documentation](https://www.sqlite.org/withoutrowid.html) recommends it for keys that are texts or have several columns, as long as the rows are short, at most about 200 bytes with pages of 4 kB. The reason is the fan-out again: these trees keep whole rows on their inner pages too, and long rows make the tree high.

## SQL Server leaves the choice to you

In SQL Server a table is a heap until somebody creates a clustered index, and that index [need not be](https://learn.microsoft.com/en-us/sql/relational-databases/indexes/clustered-and-nonclustered-indexes-described) the primary key. These lines have not been run for this note:

<!-- run: no -->
```sql
CREATE TABLE orders (
    order_id    INT NOT NULL PRIMARY KEY NONCLUSTERED,
    customer_id INT NOT NULL,
    order_date  DATE NOT NULL
);
CREATE UNIQUE CLUSTERED INDEX orders_by_customer ON orders (customer_id, order_id);
```

Without the word `NONCLUSTERED` the primary key would have become the clustered index by itself. The other indexes store the clustering key, as in InnoDB, and in a heap the address of the row, made of file, page and slot. If the clustering key is not unique, SQL Server [adds a number of 4 bytes](https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-index-design-guide) to tell the rows apart. Microsoft advises a clustered index for most tables and [heaps](https://learn.microsoft.com/en-us/sql/relational-databases/indexes/heaps-tables-without-clustered-indexes) mainly for data that are loaded in bulk and thrown away again.

## What the arrangement does not promise

A table that is arranged by customer does not return its rows by customer. Without `ORDER BY` a database may deliver them in any order, and it makes use of that. If somebody else is just reading a large table from the front, PostgreSQL lets a second reader [join in the middle](https://www.postgresql.org/docs/18/runtime-config-compatible.html#GUC-SYNCHRONIZE-SEQSCANS) and catch up on the beginning later. Write the `ORDER BY`. If the rows already lie in the right order, it costs next to nothing.

And how much is all of this worth? If the whole table fits into memory, 344 pages are visited in less than a millisecond, and nobody will notice. Suppose instead that they must come from an SSD that needs 0.1 ms for each: 34 ms, still bearable. With a hard disk of 8 ms it would be almost three seconds. Locality matters when the table is larger than the memory and a query wants dozens of rows that belong together. For a single row it does not matter at all, and for a report over everything the question is a different one, namely whether one should store [rows or columns](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md).

## Questions

<details>
<summary>1. A customer has 6,370 orders in the heap of 6,370 pages. How many pages do they touch? And how many orders would a customer need to touch 99% of the pages?</summary>

With $k=N$ the formula gives $N(1-1/e)$, that is 63% or 4,027 pages, and not all of them. Some pages hold two or three of the orders, and others none. For 99% the share of missed pages $e^{-k/N}$ must be 0.01, so $k=N\ln100=4.6\cdot6370\approx29{,}300$ orders, 3% of the table. From there on, and in fact much earlier, it is cheaper to read the whole table from front to back than to go through the index.

</details>

<details>
<summary>2. A colleague wants to speed up "my orders" in MySQL and proposes an index on <code>(customer_id, order_date, status)</code> of the ordinary table. Is that as good as the table arranged by customer?</summary>

For this query it is. The page shows the number, the date and the status of the orders. The number is the primary key and is in the index anyway, so the index has everything, and the rows of one customer lie next to each other in it. The table itself is not needed at all. The index is a second, smaller copy of the table in another arrangement, with new entries going to many places, but the table stays compact. If the page shows more columns next year, the index no longer covers the query, and all the visits to the table are back.

</details>

<details>
<summary>3. In which order would you load <code>orders_by_customer</code> to get full pages, and how long would they stay full?</summary>

Sorted by customer: `INSERT ... SELECT ... ORDER BY customer_id, order_id`. The keys then grow, and InnoDB fills the pages to 15/16, so the table takes about 2,600 leaves like the original. After that each new order goes into the middle of a full page and splits it. As the shop grows by some percent, many pages split, and in the end the table is back at about 69%.

</details>

<details>
<summary>4. Two copies of a table have the primary key on a growing number. One is in PostgreSQL, one in InnoDB, and both have five secondary indexes. Which one has less work with <code>UPDATE ... SET status = 'completed'</code>, if status is in none of the indexes?</summary>

In InnoDB the row changes on its page, its key stays, and no secondary index is touched. In PostgreSQL there will be a new version of the row. If it finds room on the same page, no index is touched either. If the page is full, the new version gets an address on another page, and the primary key and all five indexes need a new entry. That is why tables with many updates are given a fill factor below 100 in PostgreSQL.

</details>
