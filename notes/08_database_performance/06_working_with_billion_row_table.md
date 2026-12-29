# Working with Billion-Row Tables

A chain with a thousand shops wants to use the bookshop's software. Our shop has collected a million orders in three years, so the chain will have a billion. The first reaction in the meeting is that this needs a cluster, or at least another kind of database.

Before anybody buys one, a small calculation. Three years have 95 million seconds. A billion orders in three years are eleven orders per second. One small server commits a thousand transactions per second without effort. The writing is not the problem. In this note we follow the table `orders` from a million rows to a billion. We calculate how large it gets, measure what becomes slow on the way and what does not, and make the two changes that are cheap today and very expensive later.

## How large is it?

An order in PostgreSQL takes [52 bytes](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/04_database_pages.md): 24 for the header of the row, 22 for the four columns, 2 to round up, and 4 for the entry in the page's directory. A page has 8,192 bytes, of which 24 are its own header, so

$$
\left\lfloor\frac{8168}{52}\right\rfloor=157\ \text{rows per page},\qquad
\frac{10^9}{157}=6{,}369{,}427\ \text{pages}=52\ \text{GB} .
$$

The index on `order_id` has 20 bytes for each row, 366 entries on a leaf and 285 on an inner page, as calculated in the note on [B-trees](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md). A billion rows need 2.7 million leaves, these need 9,587 inner pages, these 34, and those one root. That makes four levels and 22 GB.

Is this right? The program [`billion.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/billion.py) does the same calculation, and it builds the table with one million and with ten million rows to compare. Then it measures five everyday operations on both and multiplies the times for ten million by a hundred.

<!-- run: postgres big varies: /[\d.]+ m?s\b/ /\d+ min/ / +/ -->
```console
$ python -m billion
orders                      table pages   index pages   levels   together
    1,000,000 calculated          6,370         2,744        3    0.07 GB
    1,000,000 measured            6,370         2,745        3    0.07 GB
   10,000,000 calculated         63,695        27,420        3    0.75 GB
   10,000,000 measured           63,695        27,422        3    0.75 GB
1,000,000,000 calculated      6,369,427     2,741,863        4   74.64 GB

                               1 million   10 million   a billion
find one order                    0.4 ms       0.7 ms      0.7 ms
count all orders                  0.05 s       0.54 s     54.23 s
add a column with a default       1.7 ms       3.6 ms      3.6 ms
index on the customer             0.51 s       5.60 s       9 min
change order_id to BIGINT         1.37 s      13.06 s      22 min
```

The sizes agree to within two pages, so the last line of the first table deserves trust. The billion orders with their index need 75 GB. With the order lines, which are 1.8 times as many, and their index it is about 210 GB. That is a disk for a laptop.

## What grows and what does not

The second table is the important one. Its rows fall into two groups.

![Time against the number of rows on double logarithmic axes, measured at one and ten million and continued to a billion: finding one order and adding a column stay flat at about a millisecond, counting, building an index and changing a type grow in proportion to minutes](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/06_working_with_billion_row_table_growth.svg)

Finding one order costs the same with a million rows and with ten, and with a billion it is one more page, because the tree has one more level. The 9,622 inner pages are 79 MB and always in memory. So each search needs at most two pages from the disk, one leaf and one page of the table. The same holds for everything that goes through an index and wants a few rows: the page of an order, a customer's last twenty orders, the check of a stock. For the customer the shop is as fast as on the first day.

Everything that touches *all* rows grows with the table. A `SELECT count(*)` that took a blink takes most of a minute, and this only if the 52 GB are in memory. From a disk that reads 2 GB per second it is 26 seconds more, and from a rented one limited to 200 MB per second more than four minutes. So the rule for a large table is a question to be asked of each statement: how many rows does it touch, and does this number grow with the table or only with the answer?

Some habits that were harmless fail this test. A page number at the bottom of a list needs the total count and then [reads all pages before the wanted one](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/09_pagination_and_large_result_sets.md). `SELECT *` without a limit fills the memory of the program. And where somebody only wants to know roughly how many orders there are, the statistics know it for free:

<!-- run: postgres big -->
```sql
SELECT reltuples::bigint AS about FROM pg_class WHERE relname = 'orders';
```
```text
  about
---------
 1000000
(1 row)
```

The maintenance is hit as well. An index is built in minutes instead of half a second, and in the ordinary form nobody can write to the table meanwhile, so use [`CREATE INDEX CONCURRENTLY`](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/11_index_maintenance_bloat_and_online_operations.md). The automatic [vacuum](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) waits for a hundred million dead rows, unless it is told to come earlier. A [backup](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/01_backup_and_recovery_strategies.md) of 210 GB needs almost 18 minutes at 200 MB per second, in one direction and in the other.

## The number that runs out

The last line of the measurement looks like a curiosity. Who changes the type of a column? Everybody who has chosen `INTEGER` for the key of a table that grew:

```sql
INSERT INTO orders VALUES (2147483647, 1, '2026-01-01', 'open');
INSERT INTO orders VALUES (2147483648, 1, '2026-01-01', 'open');
```
```text
INSERT 0 1
ERROR:  integer out of range
```

An `INTEGER` has 32 bits, one of them for the sign, and ends at $2^{31}-1$, a little over two billion. With a billion orders in three years the chain has used 47% of the numbers. If it keeps this pace, the shop stops selling after six and a half years, in the middle of a normal day. A sequence loses numbers with every transaction that is rolled back, so it may come sooner.

Changing the column to `BIGINT` writes the whole table and its indexes anew. In our calculation this takes about twenty minutes in memory, on a slow disk it can be hours, and during that time nobody can even read the orders. With a million rows it takes a second. This is the first of the two changes to make early. The larger number costs 8 bytes in each row, since the 4 additional bytes push the row over the next multiple of eight: 136 rows per page instead of 157. That is a modest price.

If it is too late, one goes the long way: add a second column, which takes milliseconds as the table above shows, fill it in portions, keep it up to date with a trigger, and exchange the two at the end. The note on [migration](https://github.com/djeada/Databases-Notes/blob/main/notes/11_security_best_practices/04_database_migration.md) treats such changes in a running shop.

## Cutting it into years

The second change prepares the farewell. Ten years later nobody looks at the first year any more, and it should go. In one large table that means finding, deleting and cleaning up some 300 million rows. If each year is a separate piece, a **partition**, one drops the piece. How this works, and why the primary key must then contain the date, is described in the note on [partitioning](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md). Here we want to get there with a table that is already full, and without copying it.

The old table becomes the first partition of a new one. We prepare what is needed while the shop is open: the new, empty table, a unique index with both columns, and the promise that all dates lie before 2026.

```sql
DELETE FROM orders WHERE order_id = 2147483647;
CREATE TABLE orders_new (LIKE orders INCLUDING DEFAULTS INCLUDING CONSTRAINTS, PRIMARY KEY (order_id, order_date))
PARTITION BY RANGE (order_date);
CREATE UNIQUE INDEX CONCURRENTLY orders_id_date ON orders (order_id, order_date);
ALTER TABLE orders ADD CONSTRAINT until_2025 CHECK (order_date < '2026-01-01') NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT until_2025;
```

`NOT VALID` adds the condition for new rows at once and leaves the old ones unchecked. `VALIDATE` then reads the table once, while the shop goes on writing. Without this preparation, attaching would read all rows itself while the table is locked. Now the exchange is only a matter of names. It takes milliseconds, but it has to wait until every transaction that uses the table has ended, so choose a quiet hour:

<!-- run: postgres big varies: /\d+ m?s/ -->
```sql
SELECT now() AS start \gset
BEGIN;
ALTER TABLE order_items DROP CONSTRAINT order_items_order_id_fkey;
ALTER TABLE orders DROP CONSTRAINT orders_pkey;
ALTER TABLE orders ADD PRIMARY KEY USING INDEX orders_id_date;
ALTER TABLE orders RENAME TO orders_until_2025;
ALTER TABLE orders_new RENAME TO orders;
ALTER TABLE orders ATTACH PARTITION orders_until_2025 FOR VALUES FROM (MINVALUE) TO ('2026-01-01');
CREATE TABLE orders_2026 PARTITION OF orders FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');
COMMIT;
SELECT ceil(1000 * extract(epoch FROM clock_timestamp() - :'start')) || ' ms' AS duration;
SELECT tableoid::regclass AS partition, count(*) FROM orders GROUP BY 1;
```
```text
BEGIN
ALTER TABLE
ALTER TABLE
ALTER TABLE
ALTER TABLE
ALTER TABLE
ALTER TABLE
CREATE TABLE
COMMIT
 duration
----------
 7 ms
(1 row)

     partition     |  count
-------------------+---------
 orders_until_2025 | 1000000
(1 row)
```

A million rows have changed into a partition in the time of a single page view, and a billion would take no longer, since not one of them was touched. From here on every year gets a partition of its own, and a job has to create it [before the year begins](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/02_partitioning.md#the-year-that-is-missing).

What have we paid? The key is now a pair, and nothing in the database guards the order number alone. For the same reason the foreign key of `order_items` had to go. It could only refer to both columns, and the order lines have no date. If you plan for a billion rows, copy the date into them early, and both tables can be cut in the same way.

Partitions do not make the search for one order faster. The index was fast enough already, and now there is one per partition to look into. They pay when old data leave as a block, when vacuum and index builds should work on pieces, or when most queries [ask for a period](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/10_partitioning_sharding_and_data_locality.md). Choose the pieces so large that each fits into memory together with its indexes. With a billion orders in three years, one per month has 28 million rows and 2 GB.

## Moving the past away

If the table is not partitioned, the old orders have to be moved row by row into an archive, a second table or another server. It looks like two statements, a copy and a deletion. Let us move the finished orders of January 2023 out of a copy of this month, within one transaction, as one should. Meanwhile somebody completes the last open orders of that month:

```sql
CREATE TABLE january AS SELECT * FROM orders WHERE order_date < '2023-02-01';
CREATE TABLE january_archive (LIKE january);
```

```text
A> BEGIN;
BEGIN
A> INSERT INTO january_archive SELECT * FROM january WHERE status <> 'open';
INSERT 0 17883
B> UPDATE january SET status = 'completed' WHERE status = 'open';
UPDATE 6
A> DELETE FROM january WHERE status <> 'open';
DELETE 17889
A> COMMIT;
COMMIT
A> SELECT (SELECT count(*) FROM january) AS still_there, (SELECT count(*) FROM january_archive) AS archived;
 still_there | archived
-------------+----------
           0 |    17883
(1 row)
```

![Two sessions: A copies the finished orders, B completes six open ones, A deletes all finished orders, including the six that were never copied](https://github.com/djeada/Databases-Notes/raw/refs/heads/main/assets/08_database_performance/06_working_with_billion_row_table_archive.svg)

Compare the numbers behind `INSERT` and `DELETE`. Six orders were deleted that had not been copied, and they are gone from both tables. No error was reported, and the transaction did not help, because at the default level [READ COMMITTED](https://github.com/djeada/Databases-Notes/blob/main/notes/07_concurrency_control/05_serializable_vs_repeatable_read.md) every statement sees the newest state, and the two statements saw different ones. The cure is to have only one:

```sql
INSERT INTO january SELECT * FROM january_archive;
TRUNCATE january_archive;

WITH moved AS (
    DELETE FROM january WHERE status <> 'open' RETURNING *
)
INSERT INTO january_archive SELECT * FROM moved;
```
```text
INSERT 0 17883
TRUNCATE TABLE
INSERT 0 17883
```

`RETURNING` hands over exactly the rows that were deleted. What was not deleted is not copied, and the other way round.

The program [`archive_orders.py`](https://github.com/djeada/Databases-Notes/blob/main/examples/08_database_performance/archive_orders.py) does this in a copy of the shop for the year 2023, with orders and order lines together and 10,000 orders at a time. Each batch is one statement and commits by itself. So no lock is held for long, a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/02_master_standby_replication.md) can keep up, and if the program is stopped, it goes on later where it was.

<!-- run: postgres big varies: /took [\d.]+/ -->
```console
$ python -m archive_orders
                                         orders          order_items       orders_archive  order_items_archive
before                        1,000,000   50 MB    1,820,490   91 MB            0    0 MB            0    0 MB
after the last batch            736,468   50 MB    1,339,813   91 MB      263,532   13 MB      480,677   24 MB
a year of new orders later    1,000,000   50 MB    1,820,490   91 MB      263,532   13 MB      480,677   24 MB
27 transactions, the longest took 0.31 s
```

Look at the sizes. A quarter of the rows has left, and the files of the two tables are as large as before. The space inside them is free, but it lies at the front of the file, and a file can only be cut at its end. The third line shows what the work was good for all the same: a whole year of new orders fits into the holes, and the files have not grown by a page. Archiving regularly keeps a table at its size. Archiving once, when the disk is full, frees nothing, unless one can afford to [write the table anew](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/12_write_performance_vacuum_and_bloat.md) afterward.

The 56 orders of 2023 that are still open have stayed where they were. And before any row goes, somebody should have asked how long the law wants the invoice kept, and whether the page "my orders" may forget it.

## Questions about everything

The chain's managers want to know the sales by month and region, and this touches every row, whatever one does. There are three ways to answer, and they get more expensive in this order. Store the sums, as described in the note on [materialized views](https://github.com/djeada/Databases-Notes/blob/main/notes/08_database_performance/04_materialized_views.md), so that a question reads thousands of rows and not a billion. Let a [replica](https://github.com/djeada/Databases-Notes/blob/main/notes/09_database_replication/01_intro_to_replication.md) do the reading, so that the shop does not suffer from it. Or copy the data into a [column store](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md), which reads only the columns that a question needs. For questions that nobody knows in advance, only the last one helps. The tools for thousands of times more data, such as [Spark](https://github.com/djeada/Databases-Notes/blob/main/notes/13_big_data/03_spark_sql.md), are made for tables that do not fit on one machine, and 210 GB do.

And the cluster? [Sharding](https://github.com/djeada/Databases-Notes/blob/main/notes/06_distributed_databases/03_sharding.md) spreads a table over several servers, and with it every transaction, every backup and every change of the schema. It is right when one server can no longer bear the *writing*, or when the part of the data that is in constant use no longer fits into the memory of the largest machine one can buy. At eleven orders per second, or a few hundred in the week before Christmas, the chain is far away from both. The number of rows alone is never the reason.

## Questions

<details>
<summary>1. A table of measurements gets 20,000 rows per second, each 60 bytes with its directory entry. When does it reach a billion rows, and what is different from the orders?</summary>

After $10^9/20{,}000=50{,}000$ seconds, less than 14 hours. After a year it has 630 billion rows and 38 TB, without an index. Here the size really is a problem, and so is the writing. Such a table needs partitions by day or even hour from the start, a [BRIN index](https://github.com/djeada/Databases-Notes/blob/main/notes/05_storage_and_indexing/10_specialized_index_structures.md) instead of a B-tree, and a decision about how many weeks of raw values one keeps before only the averages remain.

</details>

<details>
<summary>2. Would the archiving with two statements be safe at the level REPEATABLE READ?</summary>

No order would get lost. Both statements see the state of the beginning, in which the six orders were still open, so neither touches them. But if somebody changes one of the *finished* orders in between, the `DELETE` meets a row that has changed since, and the whole transaction ends with "could not serialize access due to concurrent update" and has to be repeated. The single statement does not need any of this.

</details>

<details>
<summary>3. Why does the program archive the order lines and the order in the same statement, and not first all lines and then all orders?</summary>

Between the two steps there would be orders without lines, and a customer who opens an old order would see an empty page or a sum of zero. If the program stopped there, it would stay like that. The foreign key only forbids the opposite, lines without an order.

</details>

<details>
<summary>4. How many rows can the index on <code>order_id</code> hold before it needs a fifth level, and how much would a search then cost?</summary>

Four levels hold $366\cdot285^3=8.5$ billion entries. With eight bytes for the key instead of four the entry still takes 20 bytes, because it had been rounded up already, so the number stays. The fifth level makes a search one page more expensive, and that page is practically always in memory. The height of the tree is the last thing to worry about.

</details>
