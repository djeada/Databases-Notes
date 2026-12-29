# Partitioning

It is January 2026, and the bookshop may throw away the orders of 2023. That is 263,588 rows out of a million, and a single `DELETE` will do. We try it on a copy of the table, and we note how much the server writes to its [log](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/07_crash_recovery_in_databases.md):

<!-- run: postgres big -->
```sql
CREATE TABLE orders_plain (LIKE orders INCLUDING ALL);
INSERT INTO orders_plain SELECT * FROM orders;
CREATE INDEX ON orders_plain (customer_id);
VACUUM ANALYZE orders_plain;
SELECT pg_size_pretty(pg_table_size('orders_plain')) AS table_size,
       pg_size_pretty(pg_indexes_size('orders_plain')) AS index_size;

SELECT pg_current_wal_insert_lsn() AS start \gset
DELETE FROM orders_plain WHERE order_date < '2024-01-01';
VACUUM orders_plain;
SELECT pg_size_pretty(pg_table_size('orders_plain')) AS table_size,
       pg_size_pretty(pg_indexes_size('orders_plain')) AS index_size,
       pg_size_pretty(pg_current_wal_insert_lsn() - :'start') AS log_written;
```
```text
CREATE TABLE
INSERT 0 1000000
CREATE INDEX
VACUUM
 table_size | index_size
------------+------------
 50 MB      | 29 MB
(1 row)

DELETE 263588
VACUUM
 table_size | index_size | log_written
------------+------------+-------------
 50 MB      | 29 MB      | 17 MB
(1 row)
```

A quarter of the rows is gone, and the files are as large as before. The server has marked each row as deleted, has written a log record for each, and the cleaning has gone through the table and both indexes. New orders will fill the holes, but the disk gets nothing back, for reasons that the note on [vacuum and bloat](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) explains.

It would be easier if the orders of 2023 lived in a table of their own. Then we could throw away the table. **Partitioning** makes this possible without changing the queries: many tables that look like one.

## A table made of tables

<!-- run: postgres big -->
```sql
CREATE TABLE orders_by_year (
    order_id    INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    order_date  DATE NOT NULL,
    status      VARCHAR(20) NOT NULL DEFAULT 'open'
) PARTITION BY RANGE (order_date);

CREATE TABLE orders_2023 PARTITION OF orders_by_year FOR VALUES FROM ('2023-01-01') TO ('2024-01-01');
CREATE TABLE orders_2024 PARTITION OF orders_by_year FOR VALUES FROM ('2024-01-01') TO ('2025-01-01');
CREATE TABLE orders_2025 PARTITION OF orders_by_year FOR VALUES FROM ('2025-01-01') TO ('2026-01-01');

INSERT INTO orders_by_year SELECT * FROM orders;
CREATE INDEX ON orders_by_year (customer_id);
VACUUM ANALYZE orders_by_year;

SELECT relname, reltuples::integer AS rows, pg_relation_size(oid) / 8192 AS pages, pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('orders_by_year', 'orders_2023', 'orders_2024', 'orders_2025') ORDER BY relname;
```
```text
CREATE TABLE
CREATE TABLE
CREATE TABLE
CREATE TABLE
INSERT 0 1000000
CREATE INDEX
VACUUM
    relname     |  rows   | pages |  size
----------------+---------+-------+---------
 orders_2023    |  263588 |  1679 | 13 MB
 orders_2024    |  334222 |  2129 | 17 MB
 orders_2025    |  402190 |  2562 | 20 MB
 orders_by_year | 1000000 |     0 | 0 bytes
(4 rows)
```

`orders_by_year` has no pages at all. It is a name, a list of columns and a rule. The column in the rule, here `order_date`, is the **partition key**. The three **partitions** are ordinary tables, each with its own file and its own part of the index. The first bound belongs to the partition and the second does not, so that New Year's Day falls into exactly one of them. We insert into the big table, and PostgreSQL puts each row into the right one. If somebody corrects the date of an order from December to January, the row moves to the other table.

Now the old year goes in one line:

<!-- run: postgres big varies: /\d+ (kB|bytes)/ -->
```sql
SELECT pg_current_wal_insert_lsn() AS start \gset
ALTER TABLE orders_by_year DETACH PARTITION orders_2023 CONCURRENTLY;
SELECT pg_size_pretty(pg_current_wal_insert_lsn() - :'start') AS log_written;
SELECT count(*) FROM orders_by_year;
SELECT count(*) FROM orders_2023;
```
```text
ALTER TABLE
 log_written
-------------
 21 kB
(1 row)

 count
--------
 736412
(1 row)

 count
--------
 263588
(1 row)
```

Kilobytes instead of megabytes, and it would be hardly more for a billion rows, since only entries in the catalog have changed. `orders_2023` is an independent table again. We can keep it for a while, save it with `pg_dump -t orders_2023`, and drop it. Then its 13 MB return to the disk at once.

Without `CONCURRENTLY` the command needs a lock that [nobody else may share](https://www.postgresql.org/docs/18/ddl-partitioning.html#DDL-PARTITIONING-DECLARATIVE-MAINTENANCE). It would wait for the last long report, and every new customer would [wait behind it](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/01_shared_vs_exclusive_locks.md#the-table-has-locks-as-well). With `CONCURRENTLY` it still waits for the report, but the others go on. For the rest of the note we want the year back:

<!-- run: postgres big -->
```sql
ALTER TABLE orders_by_year ATTACH PARTITION orders_2023 FOR VALUES FROM ('2023-01-01') TO ('2024-01-01');
```

## Which parts are read?

How many orders were there in December 2025? The planner compares the condition with the bounds of the partitions and leaves out those that cannot contain an answer. This is called **partition pruning**. (Parallel workers are switched off to keep the plans short.)

```sql
SET max_parallel_workers_per_gather = 0;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT count(*) FROM orders_by_year WHERE order_date BETWEEN '2025-12-01' AND '2025-12-31';
```
```text
SET
                                         QUERY PLAN
---------------------------------------------------------------------------------------------
 Aggregate (actual rows=1.00 loops=1)
   Buffers: shared hit=2562
   ->  Seq Scan on orders_2025 orders_by_year (actual rows=54980.00 loops=1)
         Filter: ((order_date >= '2025-12-01'::date) AND (order_date <= '2025-12-31'::date))
         Rows Removed by Filter: 347210
         Buffers: shared hit=2562
 Planning:
   Buffers: shared hit=32
(8 rows)
```

Only `orders_2025` appears, with its 2,562 pages. All three together have 6,370. But the planner must be able to recognize the condition. If we ask for the year in a different way, all three are read:

```sql
EXPLAIN (COSTS OFF) SELECT count(*) FROM orders_by_year WHERE extract(year FROM order_date) = 2025;
```
```text
                               QUERY PLAN
-------------------------------------------------------------------------
 Aggregate
   ->  Append
         ->  Seq Scan on orders_2023 orders_by_year_1
               Filter: (EXTRACT(year FROM order_date) = '2025'::numeric)
         ->  Seq Scan on orders_2024 orders_by_year_2
               Filter: (EXTRACT(year FROM order_date) = '2025'::numeric)
         ->  Seq Scan on orders_2025 orders_by_year_3
               Filter: (EXTRACT(year FROM order_date) = '2025'::numeric)
(8 rows)
```

The planner knows the bounds of `order_date`, not those of `extract(year FROM order_date)`. An index on `order_date` has [the same trouble](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/05_indexing.md) with such a condition, and the cure is the same: write `order_date >= '2025-01-01' AND order_date < '2026-01-01'`.

If the value becomes known only while the query runs, for example from a subquery, PostgreSQL prunes at that moment. The plan then lists all parts, and some of them are marked `never executed`.

And what if the question does not mention the date? Alice wants to see all her orders:

```sql
EXPLAIN (COSTS OFF) SELECT * FROM orders_by_year WHERE customer_id = 1;
```
```text
                          QUERY PLAN
--------------------------------------------------------------
 Append
   ->  Bitmap Heap Scan on orders_2023 orders_by_year_1
         Recheck Cond: (customer_id = 1)
         ->  Bitmap Index Scan on orders_2023_customer_id_idx
               Index Cond: (customer_id = 1)
   ->  Bitmap Heap Scan on orders_2024 orders_by_year_2
         Recheck Cond: (customer_id = 1)
         ->  Bitmap Index Scan on orders_2024_customer_id_idx
               Index Cond: (customer_id = 1)
   ->  Bitmap Heap Scan on orders_2025 orders_by_year_3
         Recheck Cond: (customer_id = 1)
         ->  Bitmap Index Scan on orders_2025_customer_id_idx
               Index Cond: (customer_id = 1)
(13 rows)
```

PostgreSQL has to look into the index of every partition, because each index knows only its own year. The trees have three levels, so it reads three pages in each, and then the seven rows. That makes $3\cdot3+7=16$ pages. In the undivided table one search is enough, and it takes $3+7=10$.

![The three partitions drawn as blocks as wide as their number of pages, once for each question. December 2025 reads only the last block, the same condition with extract reads all three, and Alice's orders read a few pages in each](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/02_partitioning_pruning.svg)

So partitioning makes some questions cheaper and others more expensive, and the key decides which.

## How many parts?

If the year is good, is the month better? Let the table have $k$ parts of equal size, and let the tree in each of them have $h$ levels. A question that names the date reads about $1/k$ of the table, but never less than the rows it is looking for. A question for one customer with $r$ orders reads

$$
\text{pages}=k\cdot h+r .
$$

Smaller parts have lower trees, but $h$ falls much more slowly than $k$ grows. [`how_many_parts.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/how_many_parts.py) cuts the million orders into smaller and smaller pieces and counts. For December it asks how many orders were cancelled:

```console
$ python -m how_many_parts
cut by     parts   pages read for         locks for
                   December     Alice      Alice
nothing        1      6,370        10          4
years          3      2,562        16          8
quarters      12        783        31         26
months        36        351        79         74
weeks        157        359       321        316
days       1,096        366     2,199      2,194
(index)        1        401        10          6
```

For 36 months the trees have two levels, and $36\cdot2+7=79$. For 1,096 days we get $1096\cdot2+7=2199$, for seven orders. The month answers the first question with 351 pages instead of 6,370, and smaller parts do not help any further, because December is as large as it is.

![Pages read against the number of parts on logarithmic scales. The question for December falls until there is one part per month and then stays flat. The question for Alice rises in a straight line](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/02_partitioning_parts.svg)

The last column counts the locks. Before a query reads a table or an index, even an empty one, it has to lock it, and before that the planner must have loaded its description. PostgreSQL handles [up to a few thousand partitions](https://www.postgresql.org/docs/18/ddl-partitioning.html#DDL-PARTITIONING-DECLARATIVE-BEST-PRACTICES) fairly well, if most queries need only a few of them. Take the largest pieces that still do the job. If you throw away whole years, that is a year, or a month if a year has become too big to handle.

The last row of the table should make you modest. A single table with an ordinary index on `order_date` answers the question for December with 401 pages, almost as few as with 36 monthly parts. The orders lie in the table in the order in which they came in, so the index finds December in one piece. Speed alone is a poor reason for partitioning. The good reason is what we did at the beginning: a large part of the table that is thrown away, moved or loaded at once.

## The number that is no longer unique

So far our table has no primary key. We add the obvious one:

```sql
ALTER TABLE orders_by_year ADD PRIMARY KEY (order_id);
```
```text
ERROR:  unique constraint on partitioned table must include all partitioning columns
DETAIL:  PRIMARY KEY constraint on table "orders_by_year" lacks column "order_date" which is part of the partition key.
```

A unique index finds out in one search whether a number exists already. Here there is no index over the whole table, only one per year, and PostgreSQL refuses to search them all for each new order. If the date is a part of the key, equal keys always land in the same partition, and one search is enough again:

```sql
ALTER TABLE orders_by_year ADD PRIMARY KEY (order_id, order_date);
INSERT INTO orders_by_year VALUES (101, 3, '2025-06-01', 'open');
SELECT tableoid::regclass AS stored_in, * FROM orders_by_year WHERE order_id = 101;
```
```text
ALTER TABLE
INSERT 0 1
  stored_in  | order_id | customer_id | order_date |  status
-------------+----------+-------------+------------+-----------
 orders_2023 |      101 |       23640 | 2023-01-01 | completed
 orders_2025 |      101 |           3 | 2025-06-01 | open
(2 rows)
```

But it does not mean the same. There are now two orders with the number 101, and the primary key has nothing against it. The next consequence follows at once. The lines of an order refer to the number of the order, and a foreign key needs something unique to point at:

```sql
CREATE TABLE lines (order_id INTEGER REFERENCES orders_by_year (order_id), line_number INTEGER);
```
```text
ERROR:  there is no unique constraint matching given keys for referenced table "orders_by_year"
```

The lines would have to carry the date as well. That sounds like waste, but it is often what you want, because then they can be partitioned by the same date, and the lines of 2023 can go together with their orders.

What do you do about the number? Mostly it is enough that it comes from a sequence, as nobody else hands out numbers. Then the key of two columns is only a formality. If the number comes from outside, for example from a payment service, keep it in a small undivided table with a real `UNIQUE` constraint, and insert there in the same transaction. Or choose the key differently. In our shop the number grows together with the date, so `PARTITION BY RANGE (order_id)` would also give one piece per year or so. The primary key would stay honest, and in exchange no question about a date could be pruned.

## The year that is missing

On the second of January the first order of the new year arrives:

```sql
DELETE FROM orders_by_year WHERE order_id = 101 AND customer_id = 3;
INSERT INTO orders_by_year VALUES (1000001, 1, '2026-01-02', 'open');
```
```text
DELETE 1
ERROR:  no partition of relation "orders_by_year" found for row
DETAIL:  Partition key of the failing row contains (order_date) = (2026-01-02).
```

This is the classic accident with partitions, and it happens at midnight on New Year's Eve. Somebody has to create the new part in advance, by a job that runs well before it is needed and that complains loudly if it fails. A safety net seems to be a **default partition**, which takes everything that fits nowhere else. Watch what comes of it:

```sql
CREATE TABLE orders_other PARTITION OF orders_by_year DEFAULT;
INSERT INTO orders_by_year VALUES (1000001, 1, '2026-01-02', 'open');
CREATE TABLE orders_2026 PARTITION OF orders_by_year FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');
ALTER TABLE orders_by_year DETACH PARTITION orders_2023 CONCURRENTLY;
```
```text
CREATE TABLE
INSERT 0 1
ERROR:  updated partition constraint for default partition "orders_other" would be violated by some row
ERROR:  cannot detach partitions concurrently when a default partition exists
```

The order was accepted, and now the net is in the way. The year 2026 cannot be created, because one of its rows lies in the wrong place. PostgreSQL also has to [look through the default partition](https://www.postgresql.org/docs/18/ddl-partitioning.html#DDL-PARTITIONING-DECLARATIVE-MAINTENANCE) each time to find that out, while everybody waits. And `CONCURRENTLY` is not possible any more. We get out of it like this:

```sql
BEGIN;
ALTER TABLE orders_by_year DETACH PARTITION orders_other;
CREATE TABLE orders_2026 PARTITION OF orders_by_year FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');
INSERT INTO orders_by_year SELECT * FROM orders_other;
DROP TABLE orders_other;
COMMIT;
SELECT tableoid::regclass AS stored_in, * FROM orders_by_year WHERE order_date >= '2026-01-01';
```
```text
BEGIN
ALTER TABLE
CREATE TABLE
INSERT 0 1
DROP TABLE
COMMIT
  stored_in  | order_id | customer_id | order_date | status
-------------+----------+-------------+------------+--------
 orders_2026 |  1000001 |           1 | 2026-01-02 | open
(1 row)
```

For one row this is easy, for ten million rows it is a bad evening. I would rather create the parts for two years ahead and do without the net.

An old table without partitions can be brought into this form without copying it. Make a new, empty partitioned table, give the old one a `CHECK` constraint that says what the bounds will say, for example `order_date < '2026-01-01'`, and attach it as the first partition. PostgreSQL then [trusts the constraint](https://www.postgresql.org/docs/18/sql-altertable.html#SQL-ALTERTABLE-ATTACH-PARTITION) and does not have to read the table.

One thing does not look after itself. Autovacuum takes care of each partition as of any table, but it [never analyzes the whole](https://www.postgresql.org/docs/18/routine-vacuuming.html#VACUUM-FOR-STATISTICS). Run `ANALYZE orders_by_year` after loading and from time to time, or the planner works with old statistics.

## Not only by date

Ranges are one way of dividing. PostgreSQL knows two more. `PARTITION BY LIST (country)` with `FOR VALUES IN ('DE', 'AT')` suits a column with a few values, such as countries or branches. The parts are as unequal as the countries are, but the data of a branch that has been sold can leave in one piece.

`PARTITION BY HASH` calculates a number from the key and lets the remainder decide:

```sql
CREATE TABLE wishes (customer_id INTEGER NOT NULL, product_id INTEGER NOT NULL) PARTITION BY HASH (customer_id);
CREATE TABLE wishes_0 PARTITION OF wishes FOR VALUES WITH (MODULUS 4, REMAINDER 0);
CREATE TABLE wishes_1 PARTITION OF wishes FOR VALUES WITH (MODULUS 4, REMAINDER 1);
CREATE TABLE wishes_2 PARTITION OF wishes FOR VALUES WITH (MODULUS 4, REMAINDER 2);
CREATE TABLE wishes_3 PARTITION OF wishes FOR VALUES WITH (MODULUS 4, REMAINDER 3);
INSERT INTO wishes SELECT customer_id, 20 FROM customers;
SELECT tableoid::regclass AS stored_in, count(*), (array_agg(customer_id ORDER BY customer_id))[1:6] AS first_ones
FROM wishes GROUP BY tableoid ORDER BY 1;
```
```text
CREATE TABLE
CREATE TABLE
CREATE TABLE
CREATE TABLE
CREATE TABLE
INSERT 0 50000
 stored_in | count |     first_ones
-----------+-------+--------------------
 wishes_0  | 12536 | {1,12,14,16,17,26}
 wishes_1  | 12473 | {3,5,8,9,11,19}
 wishes_2  | 12509 | {2,13,18,23,25,27}
 wishes_3  | 12482 | {4,6,7,10,15,22}
(4 rows)
```

The parts are nearly equal, and neighbors are scattered, so a question for the customers 1 to 100 reads all four. None of these parts will ever be old, so nothing can be thrown away. On a single server hashing is therefore rarely worth it. Its real home is the distribution over [several servers](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md).

A partition can itself be partitioned, for example each year by a hash of the customer. Then the numbers multiply: ten years with 16 parts each are 160 tables, and we have seen what Alice pays for that.

## The same in MySQL

MySQL declares the parts together with the table. The rule about unique keys is the same as in PostgreSQL. On top of that, a partitioned InnoDB table can have [no foreign keys at all](https://dev.mysql.com/doc/refman/9.7/en/partitioning-limitations.html), neither its own nor one that points to it.

<!-- run: mysql -->
```sql
CREATE TABLE sales (
    order_id   INTEGER,
    order_date DATE,
    PRIMARY KEY (order_id, order_date)
) PARTITION BY RANGE COLUMNS (order_date) (
    PARTITION p2023 VALUES LESS THAN ('2024-01-01'),
    PARTITION p2024 VALUES LESS THAN ('2025-01-01'),
    PARTITION p2025 VALUES LESS THAN ('2026-01-01'),
    PARTITION later VALUES LESS THAN (MAXVALUE)
);
INSERT INTO sales VALUES (1, '2022-12-30'), (2, '2023-05-05'), (3, '2024-05-05'), (4, '2025-05-05'), (5, '2026-01-02');
```

In MySQL it is `EXPLAIN FORMAT=TRADITIONAL` that shows the pruning, in a column `partitions`. Note that only the upper bounds are given, and this is a trap. Somebody is asked to delete everything *before* 2023, finds the partition with 2023 in its name, and drops it:

```sql
ALTER TABLE sales DROP PARTITION p2023;
SELECT * FROM sales;
```
```text
Query OK, 0 rows affected
Records: 0  Duplicates: 0  Warnings: 0

+----------+------------+
| order_id | order_date |
+----------+------------+
|        3 | 2024-05-05 |
|        4 | 2025-05-05 |
|        5 | 2026-01-02 |
+----------+------------+
3 rows in set
```

The order of 2022 is gone, and so is the one of May 2023. `p2023` means "less than 2024", all the way down. If you want to keep 2023, there must be a partition with the bound `'2023-01-01'` below it. `DROP PARTITION` deletes the rows without any further question.

`later` is MySQL's default partition. A new year is cut out of it with `ALTER TABLE sales REORGANIZE PARTITION later INTO (...)`, and rows that are already there move along.

For hashing MySQL has two forms. `HASH (customer_id)` needs a whole number and simply takes the remainder. `KEY (email)` takes any column and [calculates its own hash](https://dev.mysql.com/doc/refman/9.7/en/partitioning-key.html) of it first. One would expect a good mixture. [`key_parts.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/06_distributed_databases/key_parts.py) spreads 50,000 customers over two to eight parts by their e-mail address:

```console
$ python -m key_parts
parts  customers in each part
    2       0 50,000
    3  16,845 16,511 16,644
    4       0 40,910      0  9,090
    5  10,047  9,909 10,054 10,002  9,988
    6       0 16,511      0 16,845      0 16,644
    7   7,092  7,284  7,142  7,055  7,153  7,105  7,169
    8       0    900      0  9,000      0 40,010      0     90
```

![Share of 50,000 customers in each part. With four parts two are empty and one holds four fifths, with five parts all are equal](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/06_distributed_databases/02_partitioning_key.svg)

With 2, 4, 6 or 8 parts, half of them are empty. The last bit of the hash is the same for all these addresses, and the remainder modulo 4 consists of nothing but the last two bits. With 3, 5 or 7 all bits take part in the remainder, and the parts are equal. So take an odd number of parts for `KEY`, and, whatever the database, look at the counts before you rely on a hash.

## When it is worth it

The manual of PostgreSQL gives as a [rule of thumb](https://www.postgresql.org/docs/18/ddl-partitioning.html#DDL-PARTITIONING-OVERVIEW) that the table should be larger than the memory of the server. Our 50 MB are far below that, and in real life I would leave this table alone. For a bigger one ask three questions. Is there a piece that goes away or comes in as a whole? Do nearly all important queries name the key? Can we live with unique keys that contain it? Three times yes, and partitioning is a pleasure. If the first answer is no, an index usually does more for less trouble.

Partitions share one server, with its memory, its disk and its failures. They make a big table easier to handle, but they do not make room for more customers. For that the parts have to move to other machines, and then the difficulties are of [another kind](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/04_partitioning_vs_sharding.md).

## Questions

<details>
<summary>1. The table is partitioned by month and holds ten years. Bob looks at his orders and has 40 of them. How many pages are read, if the trees have two levels, and how can the page be changed so that it needs far fewer?</summary>

There are 120 parts, so $120\cdot2+40=280$ pages. If the page first shows only the orders of the last twelve months, with a button for the older ones, the query contains the date and reads $12\cdot2$ pages and the few orders of this year. Most customers will never press the button.

</details>

<details>
<summary>2. The job that creates the parts has failed, and on the first of January somebody types <code>CREATE TABLE orders_2027 PARTITION OF ...</code> while a long report is running. The shop stands still. Why, and what would have been better?</summary>

This form of `CREATE TABLE` needs a lock on the big table that nobody else may share. It waits for the report, and all new queries wait behind it. It is gentler to create an ordinary table (`LIKE orders_by_year`, with a `CHECK` constraint for the dates) and to add it with `ATTACH PARTITION`, which lets the others go on reading and writing. If there is a default partition, though, it is locked even then, and normally searched as well.

</details>

<details>
<summary>3. A colleague partitions the orders by <code>status</code>, with one part for open orders and one for the rest, because the warehouse always asks for open ones. What happens when an order is completed, and what is the usual alternative?</summary>

The status is the partition key, so the change moves the row: a delete in one table and an insert in the other, with all index entries. Every order pays for that once. The questions of the warehouse become fast, but a partial index `WHERE status = 'open'` does the same with a single table, and it leaves the primary key alone.

</details>

<details>
<summary>4. In MySQL, <code>PARTITION BY HASH (customer_id) PARTITIONS 4</code> is perfectly even for the customers 1 to 50,000. Then the shop takes over another one, whose customer numbers are all multiples of 100. What happens?</summary>

A multiple of 100 is a multiple of 4, so all of them fall into part 0. The plain remainder is even only as long as the numbers themselves are without a pattern. Five parts would be no better, since multiples of 100 are multiples of 5 too. Seven would be fine, because 100 and 7 have no common divisor.

</details>
